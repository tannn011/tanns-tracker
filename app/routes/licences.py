"""Phase 2: licence register, substance coverage, status actions and expiry alerts."""
from datetime import date, datetime
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)
from flask_login import current_user, login_required
from app.extensions import db
from app.models import (AuditLog, Authority, Company, Licence, LicenceSubstance,
                        Notification, Renewal, Substance, User)
from app.security import roles_required, visible_company_ids
from app.services import expiry_job, status_engine, signature
from app.services.audit_service import log_event

bp = Blueprint("licences", __name__, url_prefix="/licences")


@bp.route("/")
@login_required
def list_licences():
    ids = visible_company_ids(current_user)
    q = Licence.query.join(Company)
    if ids is not None:
        q = q.filter(Licence.company_id.in_(ids))
    query = (request.args.get("q") or "").strip()
    status = request.args.get("status") or ""
    category = request.args.get("category") or ""
    if query:
        like = f"%{query}%"
        q = q.filter(db.or_(Licence.licence_no.ilike(like), Company.name.ilike(like)))
    if status:
        q = q.filter(Licence.status == status)
    if category:
        q = q.filter(Licence.category == category)
    sort = request.args.get("sort", "valid_to")
    direction = request.args.get("dir", "asc")
    column = {"no": Licence.licence_no, "holder": Company.name,
              "category": Licence.category, "valid_to": Licence.valid_to,
              "status": Licence.status}.get(sort, Licence.valid_to)
    rows = q.order_by(column.desc() if direction == "desc" else column.asc()).all()
    return render_template("licences.html", rows=rows, query=query, status=status,
                           category=category, sort=sort, direction=direction,
                           colour=status_engine.colour,
                           companies=Company.query.order_by(Company.name).all(),
                           authorities=Authority.query.all(),
                           substances=Substance.query.order_by(Substance.inn_name).all())


@bp.route("/<int:lid>")
@login_required
def detail(lid):
    licence = db.session.get(Licence, lid) or abort(404)
    ids = visible_company_ids(current_user)
    if ids is not None and licence.company_id not in ids:
        abort(403)
    history = (AuditLog.query.filter_by(entity="licence", entity_id=lid)
               .order_by(AuditLog.ts.desc()).all())
    renewals = (Renewal.query.filter_by(licence_id=lid)
                .order_by(Renewal.applied_on.desc()).all())
    covered = licence.covered
    return render_template("licence_detail.html", lic=licence, covered=covered,
                           history=history, renewals=renewals,
                           colour=status_engine.colour,
                           today=date.today())


@bp.route("/new", methods=["GET", "POST"])
@bp.route("/<int:lid>/edit", methods=["GET", "POST"])
@roles_required("AUTHORITY")
def edit(lid=None):
    licence = db.session.get(Licence, lid) if lid else None
    if lid and licence is None:
        abort(404)
    companies = Company.query.order_by(Company.name).all()
    authorities = Authority.query.all()
    substances = Substance.query.order_by(Substance.inn_name).all()
    if request.method == "POST":
        f = request.form
        errors = []
        number = (f.get("licence_no") or "").strip().upper()
        try:
            issue = datetime.strptime(f["issue_date"], "%Y-%m-%d").date()
            valid_from = datetime.strptime(f["valid_from"], "%Y-%m-%d").date()
            valid_to = datetime.strptime(f["valid_to"], "%Y-%m-%d").date()
        except (KeyError, ValueError):
            errors.append("All three dates are required in YYYY-MM-DD format.")
            issue = valid_from = valid_to = None
        if not number:
            errors.append("Licence number is required.")
        if valid_to and valid_from and valid_to <= valid_from:
            errors.append("Valid-to must be later than valid-from.")
        duplicate = Licence.query.filter_by(licence_no=number)
        if licence:
            duplicate = duplicate.filter(Licence.id != licence.id)
        if number and duplicate.first():
            errors.append("That licence number already exists.")
        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("licence_form.html", lic=licence, form=f,
                                   companies=companies, authorities=authorities,
                                   substances=substances)
        if licence is None:
            licence = Licence(licence_no=number, status="ACTIVE")
            db.session.add(licence)
        before = {"licence_no": licence.licence_no, "status": licence.status}
        licence.licence_no = number
        licence.company_id = int(f["company_id"])
        licence.issuing_authority_id = int(f["authority_id"])
        licence.category = f["category"]
        licence.issue_date, licence.valid_from, licence.valid_to = issue, valid_from, valid_to
        licence.conditions_text = f.get("conditions_text")
        licence.status = status_engine.compute_status(licence)
        db.session.flush()                          # allocate id before child rows
        LicenceSubstance.query.filter_by(licence_id=licence.id).delete()
        for sub in substances:
            if f.get(f"cover_{sub.id}"):
                try:
                    annual = float(f.get(f"annual_{sub.id}") or 0) or None
                    possession = float(f.get(f"possession_{sub.id}") or 0) or None
                except ValueError:
                    annual = possession = None
                db.session.add(LicenceSubstance(licence_id=licence.id, substance_id=sub.id,
                                                annual_limit=annual, possession_limit=possession))
        log_event("LICENCE_SAVED", "licence", licence.id, before,
                  {"licence_no": number, "valid_to": str(valid_to)})
        db.session.commit()
        flash("Licence saved.", "success")
        return redirect(url_for("licences.detail", lid=licence.id))
    return render_template("licence_form.html", lic=licence, form={},
                           companies=companies, authorities=authorities,
                           substances=substances)


@bp.route("/<int:lid>/status", methods=["POST"])
@roles_required("AUTHORITY")
def change_status(lid):
    licence = db.session.get(Licence, lid) or abort(404)
    new = request.form.get("status")
    remarks = (request.form.get("remarks") or "").strip()
    if new not in ("SUSPENDED", "CANCELLED", "ACTIVE"):
        flash("Unsupported status.", "danger")
    elif new in ("SUSPENDED", "CANCELLED") and not remarks:
        flash("A reason is mandatory for suspension or cancellation.", "danger")
    elif new in ("SUSPENDED", "CANCELLED") and not signature.check_signature(
            current_user, request.form.get("signature_password"),
            request.form.get("signature_meaning") or f"{new} licence {licence.licence_no}"):
        pass  # failed signature already flashed; status unchanged
    else:
        old = licence.status
        licence.status = status_engine.compute_status(licence) if new == "ACTIVE" else new
        log_event("LICENCE_STATUS_CHANGED", "licence", licence.id,
                  {"status": old}, {"status": licence.status, "remarks": remarks})
        db.session.commit()
        flash(f"Licence is now {licence.status}.", "success")
    return redirect(url_for("licences.detail", lid=lid))


@bp.route("/run-job", methods=["POST"])
@roles_required("AUTHORITY")
def run_job():
    result = expiry_job.run()
    flash(f"Daily check: {result['status_changes']} status changes, "
          f"{result['expiry_alerts']} alerts, {result['escalations']} escalations.", "success")
    return redirect(request.referrer or url_for("licences.list_licences"))


@bp.route("/notifications")
@login_required
def notifications():
    rows = (Notification.query.filter_by(user_id=current_user.id)
            .order_by(Notification.created_at.desc()).limit(200).all())
    return render_template("notifications.html", rows=rows)


@bp.route("/notifications/<int:nid>/ack", methods=["POST"])
@login_required
def acknowledge(nid):
    n = db.session.get(Notification, nid) or abort(404)
    if n.user_id != current_user.id:
        abort(403)
    if not n.acknowledged_at:
        n.acknowledged_at = datetime.utcnow()
        log_event("ALERT_ACKNOWLEDGED", "notification", n.id, None, None)
        db.session.commit()
        flash("Alert acknowledged.", "success")
    return redirect(request.referrer or url_for("licences.notifications"))
