"""
Notification engine: templated messages, channel fan-out, delivery tracking,
retry with backoff and escalation. NOTIFY_MODE = mock | sandbox | live.
"""
import base64
import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from flask import current_app
from app.extensions import db
from app.models import Notification, Outbox, User, WhatsappContact
from app.services import settings_service
from app.services.audit_service import log_event


def wa_link(phone, text):
    digits = "".join(ch for ch in (phone or "") if ch.isdigit())
    return f"https://wa.me/{digits}?text={quote(text or '')}" if digits else None


def _store(channel, to, subject, body, status, error=None, notification_id=None):
    db.session.add(Outbox(channel=channel, to_address=to, subject=subject, body=body,
                          status=status, error=error, notification_id=notification_id))


def _send_email(n, subject, body):
    cfg = current_app.config
    mode, host = cfg["NOTIFY_MODE"], cfg["SMTP_HOST"]
    if mode == "mock" or not host:
        _store("EMAIL", n.user.email, subject, body, "MOCK-STORED",
               "Mock mode - stored in Outbox", n.id)
        return "DELIVERED" if mode == "mock" else "FAILED"
    try:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = cfg["MAIL_FROM"], n.user.email, subject
        msg.set_content(body)
        with smtplib.SMTP(host, cfg["SMTP_PORT"], timeout=20) as smtp:
            if cfg["SMTP_USE_TLS"]:
                smtp.starttls()
            if cfg["SMTP_USER"]:
                smtp.login(cfg["SMTP_USER"], cfg["SMTP_PASSWORD"])
            smtp.send_message(msg)
        _store("EMAIL", n.user.email, subject, body, "SENT", notification_id=n.id)
        return "DELIVERED"
    except Exception as exc:
        _store("EMAIL", n.user.email, subject, body, "FAILED", str(exc), n.id)
        return "FAILED"


def _send_twilio(n, channel, body):
    cfg = current_app.config
    sid, token, sender = cfg["TWILIO_ACCOUNT_SID"], cfg["TWILIO_AUTH_TOKEN"], cfg["TWILIO_FROM"]
    contacts = _contacts_for(n.user)
    to = n.user.phone or (contacts[0].phone if contacts else "no-phone")
    target = (f"whatsapp:{to}" if channel == "WHATSAPP" else to)
    from_ = (f"whatsapp:{sender}" if channel == "WHATSAPP" else sender)
    mode = cfg["NOTIFY_MODE"]
    if mode == "mock" or not (sid and token and sender):
        _store(channel, to, "(sandbox)", body, "MOCK-STORED",
               "Twilio sandbox not configured - stored in Outbox", n.id)
        return "DELIVERED" if mode == "mock" else "FAILED"
    try:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
        payload = urlencode({"To": target, "From": from_, "Body": body}).encode()
        auth = base64.b64encode(f"{sid}:{token}".encode()).decode()
        req = Request(url, data=payload, headers={
            "Authorization": "Basic " + auth,
            "Content-Type": "application/x-www-form-urlencoded"})
        with urlopen(req, timeout=20) as resp:
            ok = resp.status < 300
        _store(channel, to, "(sandbox)", body, "SENT" if ok else "FAILED", None, n.id)
        return "DELIVERED" if ok else "FAILED"
    except Exception as exc:
        _store(channel, to, "(sandbox)", body, "FAILED", str(exc), n.id)
        return "FAILED"


def deliver(n):
    """Deliver one queued/failed notification; never raises."""
    body = n.body
    subject = body.split("\n", 1)[0][:180]
    n.attempts = (n.attempts or 0) + 1
    if n.channel == "IN_APP":
        n.status = "DELIVERED"
    elif n.channel == "EMAIL":
        n.status = _send_email(n, subject, body)
    elif n.channel in ("WHATSAPP", "SMS"):
        n.status = _send_twilio(n, n.channel, body)
    else:
        n.status = "FAILED"
    return n.status


def enqueue(user, channel, code, **context):
    body = settings_service.render(code, **context)
    n = Notification(user_id=user.id, channel=channel, template_code=code,
                     body=body, status="QUEUED", attempts=0)
    db.session.add(n)
    db.session.flush()
    deliver(n)
    return n


def _contacts_for(user):
    if user.company_id:
        return [c for c in WhatsappContact.query.filter_by(company_id=user.company_id).all()
                if c.opt_in]
    return [c for c in WhatsappContact.query.filter_by(company_id=None).all() if c.opt_in]


def notify_users(users, code, channels=("IN_APP", "EMAIL", "WHATSAPP"), **context):
    """Fan out a templated message to a list of users."""
    created = []
    for user in users:
        chans = list(channels)
        if "WHATSAPP" in chans and not _contacts_for(user):
            chans.remove("WHATSAPP")
        for channel in chans:
            created.append(enqueue(user, channel, code, **context))
    db.session.commit()
    return created


def notify_company(company_id, code, **context):
    users = User.query.filter(User.role == "COMPANY",
                              User.company_id == company_id,
                              User.is_active_flag.is_(True)).all()
    return notify_users(users, code, **context)


def notify_authority(code, **context):
    users = User.query.filter(User.role == "AUTHORITY",
                              User.is_active_flag.is_(True)).all()
    return notify_users(users, code, channels=("IN_APP", "EMAIL"), **context)


def retry_failed():
    """Retry failed messages with exponential backoff."""
    cfg = current_app.config
    retried = 0
    candidates = Notification.query.filter(
        Notification.status.in_(("FAILED", "RETRYING")),
        Notification.attempts < cfg["NOTIFY_MAX_ATTEMPTS"]).all()
    for n in candidates:
        wait = timedelta(minutes=cfg["NOTIFY_BACKOFF_MINUTES"] * (2 ** max(n.attempts - 1, 0)))
        if n.created_at + wait > datetime.utcnow():
            continue
        n.status = "RETRYING"
        deliver(n)
        retried += 1
    if retried:
        log_event("NOTIFY_RETRIED", "notification", None, None, {"count": retried}, commit=True)
    db.session.commit()
    return retried


def escalate(notification, **context):
    """Raise an authority escalation for an unacknowledged notice."""
    notification.escalation_level = (notification.escalation_level or 0) + 1
    notify_authority("ESCALATION", **context)
    db.session.commit()
