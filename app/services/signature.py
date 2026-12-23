"""Electronic signature helper for approvals, rejections, suspensions and cancellations."""
from flask import flash
from app.extensions import db
from app.security import verify_password
from app.services.audit_service import log_event


def check_signature(user, password, meaning):
    """Re-enter password and record the meaning of the signature in the audit chain."""
    if not password or not verify_password(password, user.password_hash):
        flash("Electronic signature failed: password did not match.", "danger")
        return False
    if not meaning or len(meaning.strip()) < 3:
        flash("State the meaning of your signature.", "danger")
        return False
    log_event("E_SIGNATURE", "approval", None, None,
              {"meaning": meaning.strip(), "actor": user.name, "role": user.role},
              commit=True)
    return True
