"""Expiry alert scheduler job: 90/60/30/7 days, expiry day, overdue, escalation."""
from datetime import date, datetime, timedelta
from flask import current_app
from app.extensions import db
from app.models import AlertFlag, Licence, Notification, User
from app.services import status_engine
from app.services.audit_service import log_event

EXPIRY_CODES = ("EXPIRY", "OVERDUE")


def _already(key, scope_id, cycle=1):
    return AlertFlag.query.filter_by(scope_type="licence", scope_id=scope_id,
                                     cycle=cycle, threshold_key=key).first() is not None


def _mark(key, scope_id, cycle=1):
    if not _already(key, scope_id, cycle):
        db.session.add(AlertFlag(scope_type="licence", scope_id=scope_id,
                                 cycle=cycle, threshold_key=key))


def _notify_company(licence, code, days):
    company = licence.company
    text = (f"Namaste {company.contact_person},\n\n"
            f"Your licence {licence.licence_no} ({licence.category}) expires on "
            f"{licence.valid_to:%d-%b-%Y} — {days} day(s) left.\n\n"
            "Please renew before expiry:\n"
            "1. Sign in to Tann's Tracker\n"
            "2. Open Renewals and submit your renewal\n"
            "3. Upload the required documents\n"
            "4. Authority approval will extend your licence validity.\n\n"
            "— Tann's Tracker (synthetic demo data)")
    users = (User.query.filter(User.role == "COMPANY",
                               User.company_id == company.id,
                               User.is_active_flag.is_(True)).all())
    for u in users:
        db.session.add(Notification(user_id=u.id, channel="IN_APP",
                                    template_code=code, body=text, status="SENT",
                                    attempts=1, created_at=datetime.utcnow()))
    return len(users)


def _notify_authority(licence, subject, text):
    for u in User.query.filter(User.role == "AUTHORITY",
                               User.is_active_flag.is_(True)).all():
        db.session.add(Notification(user_id=u.id, channel="IN_APP",
                                    template_code="ESCALATION", body=f"{subject}\n{text}",
                                    status="SENT", attempts=1, created_at=datetime.utcnow()))


def run(today=None):
    today = today or date.today()
    thresholds = sorted(current_app.config.get("EXPIRY_THRESHOLDS", (90, 60, 30, 7)), reverse=True)
    changed = status_engine.refresh_all(today, commit=False)
    alerts = 0
    for licence in Licence.query.all():
        if licence.status == "CANCELLED":
            continue
        days = (licence.valid_to - today).days
        if days > 0:
            crossed = [t for t in thresholds if days <= t]
            if not crossed:
                continue
            nearest = min(crossed)
            for t in crossed:
                if t != nearest:
                    _mark(f"T{t}", licence.id)            # skipped runs are not re-alerted
            key = f"T{nearest}"
            if _already(key, licence.id):
                continue
            alerts += _notify_company(licence, f"EXPIRY_T{nearest}", days)
        else:
            key = "T0" if days == 0 else f"POST-{today.isoformat()}"
            if _already(key, licence.id):
                continue
            alerts += _notify_company(licence, "EXPIRED_TODAY" if days == 0 else "OVERDUE", days)
        _mark(key, licence.id)

    escalations = 0
    cutoff = datetime.utcnow() - timedelta(hours=current_app.config.get("ESCALATION_HOURS", 72))
    pending = Notification.query.filter(
        Notification.template_code.like("EXPIRY%"),
        Notification.acknowledged_at.is_(None),
        Notification.created_at <= cutoff).all()
    for n in pending:
        esc_key = f"ESC-{n.id}"
        if _already(esc_key, n.id):
            continue
        user = n.user
        company = user.company if user else None
        _notify_authority(None, "ESCALATION: unacknowledged expiry alert",
                           f"{company.name if company else 'Holder'} did not acknowledge alert #{n.id}.")
        _mark(esc_key, n.id)
        n.escalation_level = 1
        escalations += 1

    result = {"status_changes": changed, "expiry_alerts": alerts, "escalations": escalations}
    log_event("DAILY_JOB_RUN", "job", None, None, result, commit=False)
    db.session.commit()
    return result
