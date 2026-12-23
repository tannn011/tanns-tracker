"""Licence status engine — the only place status is derived from dates."""
from datetime import date, datetime
from app.extensions import db
from app.models import Licence
from app.services.audit_service import log_event

MANUAL_STATUSES = ("SUSPENDED", "CANCELLED", "RENEWAL_PENDING", "DRAFT")


def compute_status(licence, today=None):
    """Manual decisions win; otherwise derive from validity dates."""
    if licence.status in MANUAL_STATUSES:
        return licence.status
    if isinstance(today, datetime):
        today = today.date()
    today = today or date.today()
    days = (licence.valid_to - today).days
    if days < 0:
        return "EXPIRED"
    if days <= 90:
        return "EXPIRING"
    return "ACTIVE"


def colour(label):
    return {
        "ACTIVE": "band-green", "EXPIRING": "band-amber", "EXPIRED": "band-red",
        "RENEWAL_PENDING": "band-purple", "SUSPENDED": "band-purple",
        "CANCELLED": "band-grey", "DRAFT": "band-grey",
    }.get(label, "band-grey")


def refresh_all(today=None, commit=True):
    """Run only from the scheduler or a manual job button — never on page load."""
    today = today or date.today()
    changed = 0
    for licence in Licence.query.all():
        new = compute_status(licence, today)
        if new != licence.status:
            old = licence.status
            licence.status = new
            log_event("LICENCE_STATUS_CHANGED", "licence", licence.id,
                      {"status": old}, {"status": new}, commit=False)
            changed += 1
    if commit:
        db.session.commit()
    return changed
