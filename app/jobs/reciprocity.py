"""Reciprocity job — flags SALE rows without a matching buyer PURCHASE."""
from datetime import datetime, timedelta
from flask import current_app
from app.extensions import db
from app.models import AlertFlag, Flag, Transaction
from app.services import rules
from app.services.audit_service import log_event


def run():
    window = current_app.config["RECIPROCITY_WINDOW_DAYS"]
    cutoff = datetime.utcnow() - timedelta(days=window)
    sales = (Transaction.query.filter(Transaction.type == "SALE",
                                      Transaction.status == "CONFIRMED",
                                      Transaction.date_time <= cutoff).all())
    flagged = 0
    for sale in sales:
        if AlertFlag.query.filter_by(scope_type="reciprocity", scope_id=sale.id,
                                     threshold_key="RECIP").first():
            continue
        result = rules.check_reciprocity(sale)
        if not result.ok:
            db.session.add(Flag(code=result.code, severity=result.severity,
                                entity_type="txn", entity_id=sale.id, reason=result.message,
                                status="OPEN", raised_by="SYSTEM"))
            db.session.add(AlertFlag(scope_type="reciprocity", scope_id=sale.id,
                                     cycle=1, threshold_key="RECIP"))
            flagged += 1
    outcome = {"checked": len(sales), "flagged": flagged}
    log_event("RECIPROCITY_JOB_RUN", "job", None, None, outcome)
    db.session.commit()
    return outcome
