"""Phase 7 dashboard with charts, risk leaderboard and global search."""
from datetime import date
from flask import Blueprint, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from app.extensions import db
from app.models import (Batch, Company, Flag, Licence, Quota, StockLedger,
                        Substance, Transaction)
from app.security import visible_company_ids
from app.services import status_engine
from app.services import risk_service

bp = Blueprint("main", __name__)


def _months(points=12):
    today = date.today()
    out = []
    for offset in range(points):
        m, y = today.month + offset, today.year
        while m > 12:
            m, y = m - 12, y + 1
        out.append((y, m, date(y, m, 1).strftime("%b %y")))
    return out


def _scoped_flags(ids):
    from app.models import Inspection
    rows = Flag.query.all()
    if ids is None:
        return rows
    txn_owner = {t.id: t.owner_company_id for t in Transaction.query.all()}
    insp_company = {i.id: i.company_id for i in Inspection.query.all()}
    return [f for f in rows
            if (f.entity_type == "txn" and txn_owner.get(f.entity_id) in ids)
            or (f.entity_type == "inspection" and insp_company.get(f.entity_id) in ids)]


@bp.route("/")
def index():
    return redirect(url_for("main.dashboard"))


@bp.route("/dashboard")
@login_required
def dashboard():
    ids = visible_company_ids(current_user)
    today = date.today()

    def scope(q, column):
        return q.filter(column.in_(ids)) if ids is not None else q

    licences = scope(Licence.query, Licence.company_id).all()
    flags = _scoped_flags(ids)
    stats = {
        "licences": len(licences),
        "active": sum(1 for l in licences if l.status == "ACTIVE"),
        "expiring_90": sum(1 for l in licences if 0 <= (l.valid_to - today).days <= 90),
        "expired": sum(1 for l in licences if l.status == "EXPIRED"),
        "open_flags": sum(1 for f in flags if f.status == "OPEN"),
        "companies": len(ids) if ids is not None else Company.query.count(),
        "transactions": scope(Transaction.query, Transaction.owner_company_id).count(),
    }

    months = _months(12)
    forecast = [sum(1 for l in licences
                    if l.valid_to.year == y and l.valid_to.month == m) for y, m, _ in months]

    quotas = scope(Quota.query, Quota.company_id).filter_by(period_year=today.year).all()
    by_substance = {}
    for q in quotas:
        used = sum(t.quantity for t in Transaction.query.filter(
            Transaction.owner_company_id == q.company_id,
            Transaction.substance_id == q.substance_id,
            Transaction.type.in_(("SALE", "EXPORT", "WASTAGE", "DESTRUCTION"))).all()
            if t.date_time.year == today.year)
        agg = by_substance.setdefault(q.substance.inn_name, {"used": 0, "allotted": 0})
        agg["used"] += used
        agg["allotted"] += q.allotted_qty
    quota_chart = [
        {"name": name, "pct": round(v["used"] / v["allotted"] * 100, 1) if v["allotted"] else 0}
        for name, v in sorted(by_substance.items())][:8]

    severity = {s: sum(1 for f in flags if f.severity == s)
                for s in ("LOW", "MEDIUM", "HIGH")}
    recent = (scope(Transaction.query, Transaction.owner_company_id)
              .order_by(Transaction.date_time.desc(), Transaction.id.desc()).limit(6).all())
    leaderboard = (risk_service.leaderboard(Company.query.all())[:8]
                   if current_user.role == "AUTHORITY" else None)
    my_risk = (risk_service.score(current_user.company)
               if current_user.role == "COMPANY" and current_user.company else None)

    return render_template("dashboard.html", stats=stats,
                           forecast_labels=[label for _, _, label in months],
                           forecast_values=forecast, quota_chart=quota_chart,
                           severity=severity, recent=recent,
                           leaderboard=leaderboard, my_risk=my_risk,
                           colour=status_engine.colour)


@bp.route("/search")
@login_required
def search():
    q = (request.args.get("q") or "").strip()
    ids = visible_company_ids(current_user)
    results = {"licences": [], "companies": [], "batches": [], "txns": []}
    if q:
        like = f"%{q}%"
        lic_q = Licence.query.filter(Licence.licence_no.ilike(like))
        comp_q = Company.query.filter(Company.name.ilike(like))
        batch_q = Batch.query.filter(Batch.batch_no.ilike(like))
        txn_q = Transaction.query.filter(Transaction.txn_no.ilike(like))
        if ids is not None:
            lic_q = lic_q.filter(Licence.company_id.in_(ids))
            comp_q = comp_q.filter(Company.id.in_(ids))
            batch_q = batch_q.filter(Batch.company_id.in_(ids))
            txn_q = txn_q.filter(Transaction.owner_company_id.in_(ids))
        results = {"licences": lic_q.limit(40).all(),
                   "companies": comp_q.limit(40).all(),
                   "batches": batch_q.limit(40).all(),
                   "txns": txn_q.limit(40).all()}
    return render_template("search.html", q=q, results=results,
                           colour=status_engine.colour)


@bp.route("/help")
@login_required
def help_page():
    return render_template("help.html")
