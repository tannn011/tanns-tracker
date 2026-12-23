"""Explainable holder risk score (0-100). Weights live in app.config.RISK_WEIGHTS."""
from collections import defaultdict
from datetime import date, datetime
from flask import current_app
from app.extensions import db
from app.models import (Flag, Inspection, Licence, Quota, Renewal, StockLedger,
                        Substance, Transaction)


def _quota_pct(company_id):
    year = date.today().year
    quotas = Quota.query.filter_by(company_id=company_id, period_year=year).all()
    pct = 0
    for q in quotas:
        used = sum(t.quantity for t in Transaction.query.filter(
            Transaction.owner_company_id == company_id,
            Transaction.substance_id == q.substance_id,
            Transaction.type.in_(("SALE", "EXPORT", "WASTAGE", "DESTRUCTION"))).all()
            if t.date_time.year == year)
        pct = max(pct, used / q.allotted_qty * 100)
    return pct


def _wastage_ratio(company_id):
    txns = Transaction.query.filter_by(owner_company_id=company_id).all()
    inbound = sum(t.quantity for t in txns if t.type in ("MANUFACTURE", "PURCHASE", "IMPORT"))
    waste = sum(t.quantity for t in txns if t.type in ("WASTAGE", "DESTRUCTION"))
    return (waste / inbound * 100) if inbound else 0


def score(company):
    """Return {'score': int, 'band': str, 'breakdown': [...]} with reasons."""
    w = current_app.config["RISK_WEIGHTS"]
    items = []

    flags = Flag.query.filter_by(status="OPEN").all()
    txn_ids = {t.id: t.owner_company_id for t in Transaction.query.all()}
    insp_company = {i.id: i.company_id for i in Inspection.query.all()}
    relevant = []
    for f in flags:
        owner = (txn_ids.get(f.entity_id) if f.entity_type == "txn"
                 else insp_company.get(f.entity_id) if f.entity_type == "inspection" else None)
        if owner == company.id:
            relevant.append(f)

    flag_points = sum(w[f"open_flag_{f.severity.lower()}"] for f in relevant
                      if f"open_flag_{f.severity.lower()}" in w)
    if flag_points:
        items.append({"factor": "Open flags", "points": min(flag_points, 40),
                      "why": f"{len(relevant)} open flag(s)"})

    pct = _quota_pct(company.id)
    quota_points = w["quota_usage"] if pct >= 80 else 0
    if quota_points:
        items.append({"factor": "Quota usage", "points": quota_points,
                      "why": f"Highest quota utilisation {pct:.1f}%"})

    rec = sum(1 for f in relevant if f.code == "RECIPROCITY_MISMATCH")
    rec_points = min(rec * w["reciprocity_mismatch"], 20)
    if rec_points:
        items.append({"factor": "Reciprocity", "points": rec_points,
                      "why": f"{rec} unconfirmed sale(s)"})

    waste_pct = _wastage_ratio(company.id)
    waste_points = w["wastage_ratio"] if waste_pct > current_app.config["WASTAGE_MAX_PCT"] else 0
    if waste_points:
        items.append({"factor": "Wastage", "points": waste_points,
                      "why": f"{waste_pct:.1f}% of receipts"})

    late = sum(1 for r in Renewal.query.join(Licence)
               if r.licence.company_id == company.id and r.applied_on.date() > r.licence.valid_to)
    late_points = min(late * w["late_renewal"], 12)
    if late_points:
        items.append({"factor": "Late renewals", "points": late_points,
                      "why": f"{late} application(s) after expiry"})

    var = sum(1 for f in relevant if f.code == "STOCK_VARIANCE")
    var_points = min(var * w["inspection_variance"], 18)
    if var_points:
        items.append({"factor": "Inspection variance", "points": var_points,
                      "why": f"{var} variance flag(s)"})

    total = min(100, sum(i["points"] for i in items))
    band = "LOW" if total <= 33 else ("MEDIUM" if total <= 66 else "HIGH")
    return {"score": total, "band": band, "breakdown": items}


def leaderboard(companies):
    return sorted(({"company": c, **score(c)} for c in companies),
                  key=lambda r: r["score"], reverse=True)
