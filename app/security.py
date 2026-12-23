"""Security helpers: bcrypt hashing, TOTP, and role guards."""
from functools import wraps

import bcrypt
import pyotp
from flask import abort, current_app, has_app_context
from flask_login import current_user, login_required

from app.extensions import db
from app.services.audit_service import log_event


def hash_password(raw, rounds=None):
    rounds = rounds or (current_app.config.get("BCRYPT_ROUNDS", 12)
                        if has_app_context() else 12)
    return bcrypt.hashpw(raw.encode(), bcrypt.gensalt(rounds=rounds)).decode()


def verify_password(raw, hashed):
    try:
        return bcrypt.checkpw(raw.encode(), hashed.encode())
    except (ValueError, TypeError):
        return False


def new_totp_secret():
    return pyotp.random_base32()


def totp_uri(user, secret):
    return pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="Tanns Tracker v2")


def verify_totp(secret, code):
    if not secret or not code:
        return False
    return pyotp.TOTP(secret).verify(str(code).strip(), valid_window=1)


def roles_required(*roles):
    """Allow only the listed roles; everyone else gets HTTP 403."""
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def visible_company_ids(user):
    """Role-scoping used by every query and export."""
    if user.role in ("AUTHORITY", "AUDITOR"):
        return None                                  # None = all companies
    return [user.company_id] if user.company_id else []


def record_login(action, user, ip=None):
    log_event(action, "user", user.id if user else None, None, None,
              actor_id=user.id if user else None, ip=ip)
