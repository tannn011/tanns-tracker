"""Phase 4: quotas, flag workflow, inspections and the reciprocity job."""
import json
from datetime import date, datetime
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)
from flask_login import current_user, login_required
from app.extensions import db
from app.jobs import reciprocity as reciprocity_job
from app.models import (Authority, Company, Flag, Inspection, Quota, Substance,
                        Transaction)
from app.security import roles_required, visible_company_ids
from app.services import rules
from app.services.audit_service import log_event

bp = Blueprint("ops", __name__)


def _flag_scope(rows):
    ids = visible_company_ids(current_user)
    if ids is None:
        return rows
    out = []
    for f in rows:
        if f.entity_type == "txn":
            txn = db.session.get(Transaction, f.entity_id)
            if txn and txn.owner_company_id in ids:
                out.append(f)
        elif f.entity_type == "inspection":
            insp = db.session.get(Inspection, f.entity_id)
            if insp and insp.company_id in ids:
                out.append(f)
    return out


@bp.route("/quotas")
@login_required
def quotas():
    ids = visible_company_ids(current_user)
    q = Quota.query
    if ids is not None:
        q = q.filter(Quota.company_id.in_(ids))
    rows = []
    for quota in q.order_by(Quota.period_year.desc()).all():
        used = sum(t.quantity for t in Transaction.query.filter(
            Transaction.owner_company_id == quota.company_id,
            Transaction.substance_id == quota.substance_id,
            Transaction.type.in_(rules.OUTBOUND),
            Transaction.status.in_(("CONFIRMED", "FLAGGED"))).all()
            if t.date_time.year == quota.period_year)
        pct = used / quota.allotted_qty * 100
        rows.append({"q": quota, "used": used, "pct": pct})
    return render_template("quotas.html", rows=rows,
                           companies=Company.query.order_by(Company.name).all(),
                           substances=Substance.query.order_by(Substance.inn_name).all(),
                           authorities=Authority.query.all())


@bp.route("/quotas/new", methods=["POST"])
@roles_required("AUTHORITY")
def new_quota():
    f = request.form
    try:
        quota = Quota(company_id=int(f["company_id"]), substance_id=int(f["substance_id"]),
                      period_year=int(f["period_year"]), allotted_qty=float(f["allotted_qty"]),
                      allotting_authority_id=int(f["authority_id"]),
                      note=f.get("note"))
        if quota.allotted_qty <= 0:
            raise ValueError("Quantity must be positive.")
        db.session.add(quota)
        log_event("QUOTA_SET", "quota", None, None, {"company": quota.company_id,
                  "substance": quota.substance_id, "qty": quota.allotted_qty})
        db.session.commit()
        flash("Quota saved.", "success")
    except (KeyError, ValueError) as exc:
        db.session.rollback()
        flash(f"Could not save quota: {exc}", "danger")
    return redirect(url_for("ops.quotas"))


@bp.route("/flags")
@login_required
def flags():
    q = Flag.query
    if request.args.get("code"):
        q = q.filter(Flag.code == request.args["code"])
    if request.args.get("severity"):
        q = q.filter(Flag.severity == request.args["severity"])
    if request.args.get("status"):
        q = q.filter(Flag.status == request.args["status"])
    rows = _flag_scope(q.order_by(Flag.created_at.desc()).limit(300).all())
    return render_template("flags.html", rows=rows)


@bp.route("/flags/<int:fid>", methods=["GET", "POST"])
@login_required
def flag_detail(fid):
    flag = db.session.get(Flag, fid) or abort(404)
    if _flag_scope([flag]) == []:
        abort(403)
    if request.method == "POST":
        if current_user.role != "AUTHORITY":
            abort(403)
        status = request.form.get("status")
        note = (request.form.get("resolution_note") or "").strip()
        if status not in ("OPEN", "UNDER_REVIEW", "RESOLVED", "ESCALATED"):
            flash("Unknown flag status.", "danger")
        else:
            old = flag.status
            flag.status, flag.resolution_note = status, note
            flag.resolved_by = current_user.id
            log_event("FLAG_REVIEWED", "flag", flag.id, {"status": old},
                      {"status": status, "note": note})
            db.session.commit()
            flash(f"Flag marked {status}.", "success")
    return render_template("flag_detail.html", flag=flag)


@bp.route("/inspections")
@login_required
def inspections():
    ids = visible_company_ids(current_user)
    q = Inspection.query
    if ids is not None:
        q = q.filter(Inspection.company_id.in_(ids))
    rows = q.order_by(Inspection.date.desc()).all()
    return render_template("inspections.html", rows=rows)


@bp.route("/inspections/new", methods=["GET", "POST"])
@roles_required("AUDITOR")
def new_inspection():
    companies = Company.query.order_by(Company.name).all()
    substances = Substance.query.order_by(Substance.inn_name).all()
    if request.method == "POST":
        f = request.form
        try:
            company = db.session.get(Company, int(f["company_id"]))
            when = datetime.strptime(f["date"], "%Y-%m-%d").date()
        except (KeyError, ValueError):
            flash("Company and date are required.", "danger")
            return render_template("inspection_form.html", companies=companies,
                                   substances=substances)
        if company is None:
            abort(404)
        counts, variances, failed = {}, [], 0
        for sub in substances:
            raw = f.get(f"count_{sub.id}")
            if raw in (None, ""):
                continue
            try:
                physical = float(raw)
            except ValueError:
                continue
            counts[str(sub.id)] = physical
            result = rules.check_variance(company.id, sub.id, physical)
            variances.append({"substance": sub.inn_name, "result": result._asdict()})
            if not result.ok:
                failed += 1
                db.session.add(Flag(code=result.code, severity=result.severity,
                                    entity_type="inspection", entity_id=0,
                                    reason=result.message, status="OPEN", raised_by="SYSTEM"))
        insp = Inspection(auditor_id=current_user.id, company_id=company.id, date=when,
                          physical_count_json=json.dumps(counts),
                          variance_json=json.dumps(variances, default=str),
                          findings=f.get("findings") or "")
        db.session.add(insp)
        db.session.flush()
        for flag in Flag.query.filter_by(entity_type="inspection", entity_id=0).all():
            flag.entity_id = insp.id
        log_event("INSPECTION_RECORDED", "inspection", insp.id, None,
                  {"company": company.id, "variance_flags": failed})
        db.session.commit()
        flash(f"Inspection saved with {failed} variance flag(s).", "success")
        return redirect(url_for("ops.inspections"))
    return render_template("inspection_form.html", companies=companies,
                           substances=substances)


@bp.route("/reciprocity/run", methods=["POST"])
@roles_required("AUTHORITY")
def reciprocity_run():
    result = reciprocity_job.run()
    flash(f"Reciprocity check: {result['checked']} sales, {result['flagged']} flagged.", "success")
    return redirect(request.referrer or url_for("ops.flags"))
