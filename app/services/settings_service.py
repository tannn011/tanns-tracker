"""Editable notification templates (stored in Settings, defaults in code)."""
from flask import current_app
from app.extensions import db
from app.models import Settings

TEMPLATES = {
    "RENEWAL_SUBMITTED": "Renewal application submitted for licence {licence_no} ({holder}).",
    "RENEWAL_SCRUTINY": "Licence {licence_no} ({holder}) is under scrutiny.",
    "RENEWAL_QUERY": "Query raised on renewal for {licence_no} ({holder}): {query}",
    "RENEWAL_QUERY_REPLIED": "Reply received on renewal query for {licence_no} ({holder}).",
    "RENEWAL_APPROVED": "Renewal APPROVED for {licence_no} ({holder}). Valid to {expiry_date}.",
    "RENEWAL_REJECTED": "Renewal REJECTED for {licence_no} ({holder}): {query}",
    "EXPIRY": "Licence {licence_no} ({holder}) expires on {expiry_date}; {days_left} days left.",
    "ESCALATION": "Escalation: {holder} did not acknowledge the alert for {licence_no}.",
    "TXN_FLAGGED": "Transaction {txn_no} was flagged for review: {reason}",
}


class _SafeDict(dict):
    def __missing__(self, key):
        return "{%s}" % key


def template(code):
    row = db.session.get(Settings, code)
    return row.value if row else TEMPLATES.get(code, code)


def render(code, **context):
    return template(code).format_map(_SafeDict(context))


def ensure_defaults():
    for key, value in TEMPLATES.items():
        if db.session.get(Settings, key) is None:
            db.session.add(Settings(key=key, value=value, value_type="str",
                                    description="Notification template"))
    db.session.commit()
