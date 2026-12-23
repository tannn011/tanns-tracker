"""Phase 6: audit trail, report exports and public report verification."""
from flask import (Blueprint, Response, abort, flash, redirect, render_template,
                   request, url_for)
from flask_login import current_user, login_required
from app.extensions import db
from app.models import AuditLog, ReportExport, User
from app.security import roles_required
from app.services import report_service
from app.services.audit_service import verify_chain

bp = Blueprint("admin", __name__)


@bp.route("/audit")
@roles_required("AUTHORITY", "AUDITOR")
def audit_trail():
    q = AuditLog.query
    if request.args.get("action"):
        q = q.filter(AuditLog.action == request.args["action"])
    if request.args.get("entity"):
        q = q.filter(AuditLog.entity == request.args["entity"])
    if request.args.get("actor", "").isdigit():
        q = q.filter(AuditLog.actor_id == int(request.args["actor"]))
    rows = q.order_by(AuditLog.id.desc()).limit(500).all()
    actions = [r[0] for r in db.session.query(AuditLog.action).distinct().all()]
    return render_template("audit.html", rows=rows, actions=sorted(actions),
                           users=User.query.order_by(User.name).all())


@bp.route("/audit/verify", methods=["POST"])
@roles_required("AUTHORITY", "AUDITOR")
def audit_verify():
    ok, count, problems = verify_chain()
    if ok:
        flash(f"Chain intact: {count} entries verified.", "success")
    else:
        flash(f"CHAIN BROKEN: {problems[0]}", "danger")
    return redirect(url_for("admin.audit_trail", **request.args.to_dict()))


@bp.route("/reports")
@login_required
def reports_page():
    return render_template("reports.html", reports=report_service.REPORTS)


@bp.route("/reports/<kind>.<fmt>")
@login_required
def export(kind, fmt):
    if kind not in {k for k, _, _ in report_service.REPORTS} or fmt not in ("csv", "pdf"):
        flash("Unknown report.", "danger")
        return redirect(url_for("admin.reports_page"))
    data, mimetype, filename, _rid = report_service.export(kind, fmt, current_user)
    return Response(data, mimetype=mimetype,
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


@bp.route("/verify/<int:rid>")
def verify_report(rid):
    row = db.session.get(ReportExport, rid) or abort(404)
    supplied = (request.args.get("hash") or "").strip().lower()
    matches = (supplied == row.sha256) if supplied else None
    return render_template("verify.html", row=row, supplied=supplied, matches=matches)
