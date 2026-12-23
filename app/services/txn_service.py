"""Shared transaction recording used by both the UI and the JSON API."""
import hashlib
import json
from datetime import datetime
from flask import current_app
from app.extensions import db
from app.models import (Company, Licence, RuleResult, StockLedger, Substance,
                        Transaction)
from app.security import visible_company_ids
from app.services import rules
from app.services.audit_service import log_event
from app.services.notification_service import notify_company


def txn_hash(t):
    payload = json.dumps({"no": t.txn_no, "date": str(t.date_time), "type": t.type,
                          "substance": t.substance_id, "qty": t.quantity,
                          "from": t.from_company_id, "to": t.to_company_id,
                          "owner": t.owner_company_id, "ref": t.references_txn_id},
                         sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def parse_form(f, user):
    """Resolve and validate inputs; returns a dict or raises ValueError."""
    try:
        when = datetime.strptime(f.get("txn_date", ""), "%Y-%m-%d")
    except ValueError:
        raise ValueError("A valid transaction date (YYYY-MM-DD) is required.")
    substance = db.session.get(Substance, int(f.get("substance_id") or 0))
    licence = db.session.get(Licence, int(f.get("licence_id") or 0))
    if not substance or not licence:
        raise ValueError("Substance and licence are required.")
    ids = visible_company_ids(user)
    if user.role == "COMPANY" and (ids is not None and licence.company_id not in ids):
        raise PermissionError("Licence does not belong to your company.")
    try:
        quantity = float(f.get("quantity") or 0)
    except ValueError:
        quantity = 0
    if quantity <= 0:
        raise ValueError("Quantity must be positive.")
    counterparty = db.session.get(Company, int(f["counterparty_id"])) \
        if (f.get("counterparty_id") or "").isdigit() else None
    cp_licence = db.session.get(Licence, int(f["counterparty_licence_id"])) \
        if (f.get("counterparty_licence_id") or "").isdigit() else None
    override = bool(f.get("override_reason") and user.role == "AUTHORITY")
    results, verdict, closing = rules.evaluate(
        licence, substance, quantity, f.get("txn_type"), when,
        counterparty=counterparty, counterparty_licence=cp_licence,
        owner_company_id=licence.company_id, override=override)
    return {"when": when, "substance": substance, "licence": licence,
            "quantity": quantity, "type": f.get("txn_type"),
            "counterparty": counterparty, "cp_licence": cp_licence,
            "results": results, "verdict": verdict, "closing": closing,
            "override": override, "override_reason": f.get("override_reason") or None,
            "remarks": f.get("remarks") or None,
            "references_txn_id": (int(f["references_txn_id"])
                                  if (f.get("references_txn_id") or "").isdigit() else None),
            "adjustment_reason": (f.get("adjustment_reason") or "").strip() or None}


def record(data, user):
    """Persist a validated transaction, rule results, flags and stock ledger row."""
    ttype = data["type"]
    if ttype == "ADJUSTMENT" and (not data["references_txn_id"] or not data["adjustment_reason"]):
        raise ValueError("An adjustment needs a referenced transaction and a reason.")
    txn = Transaction(
        txn_no=f"TXN-{datetime.utcnow():%Y%m%d%H%M%S}-{db.session.query(Transaction).count() + 1:05d}",
        type=ttype, date_time=data["when"], substance_id=data["substance"].id,
        quantity=data["quantity"], unit=data["substance"].unit,
        from_company_id=(data["counterparty"].id if data["counterparty"] and ttype in rules.INBOUND
                         else data["licence"].company_id),
        to_company_id=(data["counterparty"].id if data["counterparty"] and ttype in rules.OUTBOUND
                       else data["licence"].company_id),
        owner_company_id=data["licence"].company_id,
        licence_used_id=data["licence"].id,
        counterparty_licence_id=(data["cp_licence"].id if data["cp_licence"] else None),
        status="FLAGGED" if data["verdict"] == "FLAG" else "CONFIRMED",
        remarks=data["remarks"], created_by=user.id,
        references_txn_id=data["references_txn_id"],
        adjustment_reason=data["adjustment_reason"])
    db.session.add(txn)
    db.session.flush()
    txn.hash = txn_hash(txn)
    for r in data["results"]:
        db.session.add(RuleResult(txn_id=txn.id, code=r.code, ok=r.ok,
                                  severity=r.severity, message=r.message))
    rules.raise_flags(txn, data["results"])
    owner = data["licence"].company_id
    opening = rules._balance(owner, data["substance"].id)
    delta = data["quantity"] if ttype in rules.INBOUND else -data["quantity"]
    db.session.add(StockLedger(company_id=owner, substance_id=data["substance"].id,
                               txn_id=txn.id, opening=opening, change=delta,
                               closing=opening + delta))
    log_event("TXN_RECORDED", "txn", txn.id, None,
              {"no": txn.txn_no, "status": txn.status, "verdict": data["verdict"]})
    db.session.commit()
    if txn.status == "FLAGGED":
        notify_company(owner, "TXN_FLAGGED", holder=data["licence"].company.name,
                       licence_no=data["licence"].licence_no, txn_no=txn.txn_no,
                       reason="; ".join(r.message for r in data["results"] if not r.ok))
    return txn
