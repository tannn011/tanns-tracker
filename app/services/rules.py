"""
Rule engine for Phase 3. One service used by the UI (and later the JSON API).
Every rule returns a coded Result with a human-readable message for the screen.
"""
from collections import namedtuple
from datetime import datetime, timedelta
from flask import current_app
from app.extensions import db
from app.models import Flag, LicenceSubstance, Quota, StockLedger, Transaction
from app.services import status_engine

Result = namedtuple("Result", "code ok message severity action")
INBOUND = ("MANUFACTURE", "PURCHASE", "IMPORT", "ADJUSTMENT")
OUTBOUND = ("SALE", "EXPORT", "WASTAGE", "DESTRUCTION")

# Rule 3: which counterparty licence categories a seller may deal with.
COMPATIBLE = {
    "MANUFACTURE": ("POSSESSION_SALE", "HOSPITAL_PHARMACY", "EXPORT", "MANUFACTURE"),
    "POSSESSION_SALE": ("HOSPITAL_PHARMACY", "POSSESSION_SALE", "MANUFACTURE"),
    "HOSPITAL_PHARMACY": ("HOSPITAL_PHARMACY", "POSSESSION_SALE"),
    "IMPORT": ("POSSESSION_SALE", "MANUFACTURE", "HOSPITAL_PHARMACY"),
    "EXPORT": ("MANUFACTURE",),
}


def _covers(licence, substance_id):
    return any(c.substance_id == substance_id for c in licence.covered)


def _quota_used(company_id, substance_id, year):
    rows = (Transaction.query.filter(
        Transaction.owner_company_id == company_id,
        Transaction.substance_id == substance_id,
        Transaction.type.in_(OUTBOUND),
        Transaction.status.in_(("CONFIRMED", "FLAGGED"))).all())
    return sum(t.quantity for t in rows if t.date_time.year == year)


def _balance(company_id, substance_id):
    row = (StockLedger.query.filter_by(company_id=company_id, substance_id=substance_id)
           .order_by(StockLedger.id.desc()).first())
    return row.closing if row else 0.0


def _possession_limit(licence, substance_id):
    row = LicenceSubstance.query.filter_by(licence_id=licence.id,
                                           substance_id=substance_id).first()
    return row.possession_limit if row else None


def evaluate(licence, substance, quantity, txn_type, on_date,
             counterparty=None, counterparty_licence=None,
             owner_company_id=None, override=False):
    """Return (results, verdict, projected_closing)."""
    results = []
    qty = float(quantity)
    owner_id = owner_company_id or licence.company_id

    # Rule 1 — LICENCE_VALID_AT_TXN
    status = status_engine.compute_status(licence, on_date)
    results.append(Result("LICENCE_VALID_AT_TXN", status == "ACTIVE",
                          f"Licence {licence.licence_no} is {status} on {on_date:%d-%b-%Y}; "
                          "it must be ACTIVE.", "HIGH", "ALLOW" if status == "ACTIVE" else "BLOCK"))
    if counterparty_licence:
        cp_status = status_engine.compute_status(counterparty_licence, on_date)
        results.append(Result("LICENCE_VALID_AT_TXN", cp_status == "ACTIVE",
                              f"Counterparty licence {counterparty_licence.licence_no} is "
                              f"{cp_status} on the transaction date.", "HIGH",
                              "ALLOW" if cp_status == "ACTIVE" else "BLOCK"))

    # Rule 2 — LICENCE_COVERS_SUBSTANCE
    covered = _covers(licence, substance.id)
    results.append(Result("LICENCE_COVERS_SUBSTANCE", covered,
                          f"Licence {licence.licence_no} "
                          f"{'covers' if covered else 'does not cover'} {substance.inn_name}.",
                          "HIGH", "ALLOW" if covered else "BLOCK"))
    if counterparty_licence:
        cp_covered = _covers(counterparty_licence, substance.id)
        results.append(Result("LICENCE_COVERS_SUBSTANCE", cp_covered,
                              f"Counterparty licence "
                              f"{'covers' if cp_covered else 'does not cover'} {substance.inn_name}.",
                              "HIGH", "ALLOW" if cp_covered else "BLOCK"))

    # Rule 3 — COUNTERPARTY_CATEGORY
    if counterparty is not None:
        allowed = COMPATIBLE.get(licence.category, ())
        cp_category = counterparty_licence.category if counterparty_licence else None
        ok = cp_category in allowed
        results.append(Result("COUNTERPARTY_CATEGORY", ok,
                              f"A {licence.category} holder "
                              f"{'may' if ok else 'may not'} deal with "
                              f"{cp_category or 'an unlicensed party'}.", "HIGH",
                              "ALLOW" if ok else "BLOCK"))

    # Rules 4 and 6 — stock position after the movement
    delta = qty if txn_type in INBOUND else -qty
    balance = _balance(owner_id, substance.id)
    closing = balance + delta
    results.append(Result("NO_NEGATIVE_STOCK", closing >= 0,
                          f"Closing stock would be {closing:g} {substance.unit} "
                          f"(opening {balance:g}); it cannot go below zero.", "HIGH",
                          "ALLOW" if closing >= 0 else "BLOCK"))
    limit = _possession_limit(licence, substance.id)
    if limit is not None:
        results.append(Result("POSSESSION_LIMIT_EXCEEDED", closing <= limit,
                              f"Projected closing stock {closing:g} exceeds the possession "
                              f"limit {limit:g} {substance.unit}.", "MEDIUM",
                              "ALLOW" if closing <= limit else "FLAG"))

    # Rule 5 — quota thresholds
    quota = Quota.query.filter_by(company_id=owner_id, substance_id=substance.id,
                                 period_year=on_date.year).first()
    if quota and txn_type in OUTBOUND:
        used = _quota_used(owner_id, substance.id, on_date.year) + qty
        pct = used / quota.allotted_qty * 100
        if pct > 100:
            results.append(Result("QUOTA_EXCEEDED", False,
                                  f"Cumulative use {used:g} exceeds the allotted "
                                  f"{quota.allotted_qty:g} ({pct:.1f}%).",
                                  "HIGH", "FLAG" if override else "BLOCK"))
        elif pct >= 100:
            results.append(Result("QUOTA_100", False,
                                  f"Quota reached: {pct:.1f}% of the allotment.",
                                  "HIGH", "FLAG"))
        elif pct >= 80:
            results.append(Result("QUOTA_80", True,
                                  f"Quota usage is {pct:.1f}% - monitor closely.",
                                  "LOW", "WARN"))

    if any(r.action == "BLOCK" for r in results):
        verdict = "BLOCK"
    elif any(r.action == "FLAG" for r in results):
        verdict = "FLAG"
    elif any(r.action == "WARN" for r in results):
        verdict = "WARN"
    else:
        verdict = "ALLOW"
    return results, verdict, closing


def can_edit(txn):
    """Rule 15 — confirmed records are immutable."""
    return (txn.status != "CONFIRMED",
            "Confirmed transactions cannot be edited; create an ADJUSTMENT with a reason.")


def raise_flags(txn, results):
    """Persist failed rules as flags so the flag module (Phase 4) can work them."""
    for r in results:
        if not r.ok and r.action in ("BLOCK", "FLAG"):
            db.session.add(Flag(code=r.code, severity=r.severity, entity_type="txn",
                                entity_id=txn.id, reason=r.message, status="OPEN",
                                raised_by="SYSTEM"))


# ---------------------------------------------------------------------------
# Phase 4 — rules 7 to 12. They run from the reciprocity job, inspections and
# form-level checks; they share the same Result shape as rules 1–6.
# ---------------------------------------------------------------------------

def check_reciprocity(sale, window_days=None):
    """Rule 7: a SALE must be matched by the buyer's PURCHASE in the window."""
    window = window_days or current_app.config["RECIPROCITY_WINDOW_DAYS"]
    buyer_id = sale.to_company_id
    start, end = sale.date_time - timedelta(days=window), sale.date_time + timedelta(days=window)
    matches = (Transaction.query.filter(
        Transaction.type == "PURCHASE", Transaction.owner_company_id == buyer_id,
        Transaction.substance_id == sale.substance_id,
        Transaction.date_time >= start, Transaction.date_time <= end,
        Transaction.status == "CONFIRMED").all())
    matched = any(abs(t.quantity - sale.quantity) < 0.001 for t in matches)
    msg = ("Buyer's purchase confirmation matched the sale."
           if matched else
           f"No matching purchase from buyer #{buyer_id} within {window} days "
           "(or the quantity differs).")
    return Result("RECIPROCITY_MISMATCH", matched, msg, "MEDIUM",
                  "ALLOW" if matched else "FLAG")


def check_variance(company_id, substance_id, physical, max_pct=None):
    """Rule 8: auditor physical count versus book stock."""
    max_pct = max_pct if max_pct is not None else current_app.config["VARIANCE_MAX_PCT"]
    book = _balance(company_id, substance_id)
    diff = physical - book
    pct = abs(diff) / book * 100 if book else 0
    ok = pct <= max_pct
    return Result("STOCK_VARIANCE", ok,
                  f"Book {book:g}, physical {physical:g}, variance {diff:g} ({pct:.1f}%; "
                  f"limit {max_pct:g}%).", "HIGH", "ALLOW" if ok else "FLAG")


def check_wastage(company_id, substance_id, start, end, max_pct=None):
    """Rule 9: wastage/destruction above a share of period throughput is flagged."""
    max_pct = max_pct if max_pct is not None else current_app.config["WASTAGE_MAX_PCT"]
    rows = (Transaction.query.filter(Transaction.owner_company_id == company_id,
                                     Transaction.substance_id == substance_id,
                                     Transaction.date_time >= start,
                                     Transaction.date_time <= end).all())
    throughput = sum(t.quantity for t in rows if t.type in INBOUND)
    waste = [t for t in rows if t.type in ("WASTAGE", "DESTRUCTION")]
    wasted = sum(t.quantity for t in waste)
    pct = (wasted / throughput * 100) if throughput else 0
    unwitnessed = any(t.type == "DESTRUCTION" and not t.witness_by for t in waste)
    ok = pct <= max_pct and not unwitnessed
    msg = (f"Wastage/destruction {wasted:g} is {pct:.1f}% of throughput "
           f"(limit {max_pct:g}%)."
           + (" Destruction lacks an Authority witness." if unwitnessed else ""))
    return Result("WASTAGE_HIGH", ok, msg, "HIGH", "ALLOW" if ok else "FLAG")


def check_structuring(company_id, substance_id, on_date, threshold=None):
    """Rule 10: several entries just under a threshold inside a short window."""
    threshold = threshold or current_app.config["STRUCTURING_THRESHOLD"]
    window = current_app.config["STRUCTURING_WINDOW_DAYS"]
    minimum = current_app.config["STRUCTURING_MIN_COUNT"]
    start = on_date - timedelta(days=window)
    rows = (Transaction.query.filter(
        Transaction.owner_company_id == company_id,
        Transaction.substance_id == substance_id,
        Transaction.quantity >= threshold * 0.9,
        Transaction.quantity < threshold,
        Transaction.date_time >= start, Transaction.date_time <= on_date).all())
    ok = len(rows) < minimum
    return Result("STRUCTURING_PATTERN", ok,
                  f"{len(rows)} transactions just under {threshold:g} in {window} days "
                  f"(limit {minimum - 1}).", "MEDIUM", "ALLOW" if ok else "FLAG")


def check_circular(company_id, counterparty_id, substance_id, on_date):
    """Rule 11: A→B→A movement of the same substance in a short window."""
    window = current_app.config["CIRCULAR_WINDOW_DAYS"]
    start = on_date - timedelta(days=window)
    back = (Transaction.query.filter(
        Transaction.owner_company_id == counterparty_id,
        Transaction.to_company_id == company_id,
        Transaction.substance_id == substance_id,
        Transaction.date_time >= start, Transaction.date_time <= on_date).first())
    ok = back is None
    return Result("CIRCULAR_TRANSFER", ok,
                  ("No circular transfer detected." if ok else
                   f"Return movement {back.txn_no} from company #{counterparty_id} "
                   f"within {window} days."), "MEDIUM", "ALLOW" if ok else "FLAG")


def check_off_hours(when):
    """Rule 12: weekend/night entries are informational, not blocking."""
    start, end = current_app.config["OFF_HOURS_START"], current_app.config["OFF_HOURS_END"]
    off = when.weekday() >= 5 or when.hour < start or when.hour >= end
    msg = (f"Entry at {when:%d %b %Y %H:%M} is inside business hours." if not off else
           f"Entry at {when:%d %b %Y %H:%M} is outside "
           f"{start:02d}:00–{end:02d}:00 on a working day.")
    return Result("OFF_HOURS_ENTRY", not off, msg, "LOW", "ALLOW" if not off else "WARN")
