"""Phase 5: renewal application workflow with stages, attachments and notifications."""
import os
from datetime import date, datetime, timedelta
from flask import (Blueprint, abort, current_app, flash, redirect, render_template,
                   request, url_for)
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename
from app.extensions import db
from app.models import (AuditLog, Licence, Renewal)
from app.security import roles_required, visible_company_ids
from app.services import notification_service as notify, signature, status_engine
from app.services.audit_service import log_event

bp = Blueprint("renewals", __name__, url_prefix="/renewals")
STAGES = ("SUBMITTED", "SCRUTINY", "QUERY_RAISED", "QUERY_REPLIED", "APPROVED", "REJECTED")
TEMPLATES = {
    "SUBMITTED": "RENEWAL_SUBMITTED", "SCRUTINY": "RENEWAL_SCRUTINY",
    "QUERY_RAISED": "RENEWAL_QUERY", "QUERY_REPLIED": "RENEWAL_QUERY_REPLIED",
    "APPROVED": "RENEWAL_APPROVED", "REJECTED": "RENEWAL_REJECTED",
}


def _scoped_renewal(rid):
    row = db.session.get(Renewal, rid) or abort(404)
    ids = visible_company_ids(current_user)
    if ids is not None and row.licence.company_id not in ids:
        abort(403)
    return row


def _upload():
    f = request.files.get("attachment")
    if not f or not f.filename:
        return None, None
    name = secure_filename(f.filename)
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext != "pdf":
        return None, "Only PDF attachments are allowed."
    stamp = f"{datetime.utcnow():%Y%m%d%H%M%S}_{name}"
    f.save(os.path.join(current_app.config["UPLOAD_DIR"], stamp))
    return stamp, None


@bp.route("/")
@login_required
def list_renewals():
    ids = visible_company_ids(current_user)
    q = Renewal.query.join(Licence)
    if ids is not None:
        q = q.filter(Licence.company_id.in_(ids))
    rows = q.order_by(Renewal.applied_on.desc()).all()
    return render_template("renewals.html", rows=rows, colour=status_engine.colour)


@bp.route("/new", methods=["GET", "POST"])
@roles_required("COMPANY")
def apply():
    ids = visible_company_ids(current_user) or []
    licences = (Licence.query.filter(Licence.company_id.in_(ids),
                                     Licence.status != "CANCELLED").all()
                if ids else [])
    if request.method == "POST":
        try:
            requested = datetime.strptime(request.form["requested_validity"], "%Y-%m-%d").date()
        except (KeyError, ValueError):
            flash("A valid requested validity date is required.", "danger")
            return render_template("renewal_form.html", licences=licences)
        if requested <= date.today():
            flash("Requested validity must be a future date.", "danger")
            return render_template("renewal_form.html", licences=licences)
        licence = db.session.get(Licence, int(request.form.get("licence_id") or 0))
        if licence is None or licence.company_id not in ids:
            abort(403)
        path, err = _upload()
        if err:
            flash(err, "danger")
            return render_template("renewal_form.html", licences=licences)
        row = Renewal(licence_id=licence.id, stage="SUBMITTED",
                      requested_validity=requested,
                      remarks=request.form.get("remarks") or None,
                      attachment_path=path, decided_by=None)
        db.session.add(row)
        licence.status = "RENEWAL_PENDING"
        ctx = {"holder": licence.company.name, "licence_no": licence.licence_no,
               "expiry_date": str(licence.valid_to), "days_left": (licence.valid_to - date.today()).days}
        notify.notify_authority("RENEWAL_SUBMITTED", **ctx)
        notify.notify_company(licence.company_id, "RENEWAL_SUBMITTED", **ctx)
        log_event("RENEWAL_SUBMITTED", "renewal", row.id, None,
                  {"licence": licence.licence_no, "requested": str(requested)})
        db.session.commit()
        flash("Renewal application submitted.", "success")
        return redirect(url_for("renewals.detail", rid=row.id))
    return render_template("renewal_form.html", licences=licences)


@bp.route("/<int:rid>", methods=["GET", "POST"])
@login_required
def detail(rid):
    row = _scoped_renewal(rid)
    licence = row.licence
    if request.method == "POST":
        stage = request.form.get("stage")
        note = (request.form.get("note") or "").strip()
        if current_user.role == "AUTHORITY":
            if stage not in ("SCRUTINY", "QUERY_RAISED", "APPROVED", "REJECTED"):
                flash("Invalid Authority stage.", "danger")
                return redirect(url_for("renewals.detail", rid=rid))
            if stage == "QUERY_RAISED" and not note:
                flash("A query needs text.", "danger")
                return redirect(url_for("renewals.detail", rid=rid))
            if stage in ("APPROVED", "REJECTED") and not signature.check_signature(
                    current_user, request.form.get("signature_password"),
                    request.form.get("signature_meaning") or f"{stage} renewal #{rid}"):
                return redirect(url_for("renewals.detail", rid=rid))
            old = row.stage
            row.stage = stage
            row.query_text = note or None
            row.decided_by = current_user.id if stage in ("APPROVED", "REJECTED") else None
            row.decided_on = datetime.utcnow() if row.decided_by else None
            if stage == "APPROVED":
                licence.valid_from = licence.valid_to + timedelta(days=1)
                licence.valid_to = row.requested_validity or (licence.valid_to + timedelta(days=365))
                licence.status = status_engine.compute_status(licence)
            elif stage == "REJECTED":
                licence.status = status_engine.compute_status(licence)
            ctx = {"holder": licence.company.name, "licence_no": licence.licence_no,
                   "expiry_date": str(licence.valid_to),
                   "days_left": (licence.valid_to - date.today()).days, "query": note}
            notify.notify_company(licence.company_id, TEMPLATES[stage], **ctx)
            log_event("RENEWAL_STAGE", "renewal", rid, {"stage": old},
                      {"stage": stage, "note": note})
            db.session.commit()
            flash(f"Renewal marked {stage}.", "success")
        elif current_user.role == "COMPANY":
            if stage != "QUERY_REPLIED" or row.stage != "QUERY_RAISED":
                abort(403)
            path, err = _upload()
            if err:
                flash(err, "danger")
                return redirect(url_for("renewals.detail", rid=rid))
            row.stage = "QUERY_REPLIED"
            row.remarks = note or row.remarks
            if path:
                row.attachment_path = path
            notify.notify_authority("RENEWAL_QUERY_REPLIED",
                                    holder=licence.company.name,
                                    licence_no=licence.licence_no,
                                    expiry_date=str(licence.valid_to),
                                    days_left=(licence.valid_to - date.today()).days)
            log_event("RENEWAL_QUERY_REPLIED", "renewal", rid, None, {"note": note})
            db.session.commit()
            flash("Reply submitted.", "success")
        else:
            abort(403)
    history = (AuditLog.query.filter_by(entity="renewal", entity_id=rid)
               .order_by(AuditLog.ts.desc()).all())
    return render_template("renewal_detail.html", row=row, history=history,
                           colour=status_engine.colour)
