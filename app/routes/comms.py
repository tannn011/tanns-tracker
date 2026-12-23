"""Phase 5: notification centre, outbox, WhatsApp desk, retries and templates."""
from datetime import datetime
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)
from flask_login import current_user, login_required
from app.extensions import db
from app.models import Notification, Outbox, WhatsappContact
from app.security import roles_required
from app.services import notification_service as notify, settings_service
from app.services.audit_service import log_event

bp = Blueprint("comms", __name__, url_prefix="/messages")


@bp.route("/")
@login_required
def centre():
    rows = (Notification.query.filter_by(user_id=current_user.id, channel="IN_APP")
            .order_by(Notification.created_at.desc()).limit(200).all())
    return render_template("notifications.html", rows=rows)


@bp.route("/<int:nid>/ack", methods=["POST"])
@login_required
def acknowledge(nid):
    n = db.session.get(Notification, nid) or abort(404)
    if n.user_id != current_user.id:
        abort(403)
    if not n.acknowledged_at:
        n.acknowledged_at = datetime.utcnow()
        log_event("ALERT_ACKNOWLEDGED", "notification", n.id)
        db.session.commit()
        flash("Alert acknowledged.", "success")
    return redirect(request.referrer or url_for("comms.centre"))


@bp.route("/outbox")
@roles_required("AUTHORITY", "AUDITOR")
def outbox():
    rows = Outbox.query.order_by(Outbox.created_at.desc()).limit(300).all()
    return render_template("outbox.html", rows=rows)


@bp.route("/retry", methods=["POST"])
@roles_required("AUTHORITY")
def retry():
    count = notify.retry_failed()
    flash(f"Retried {count} failed message(s).", "success")
    return redirect(request.referrer or url_for("comms.outbox"))


@bp.route("/whatsapp")
@roles_required("AUTHORITY", "AUDITOR")
def whatsapp_desk():
    contacts = WhatsappContact.query.order_by(WhatsappContact.id).all()
    sent_ids = {o.notification_id for o in Outbox.query.filter_by(channel="WhatsApp").all()
                if o.notification_id}
    rows = []
    for n in Notification.query.filter(Notification.channel == "IN_APP") \
            .order_by(Notification.created_at.desc()).limit(100).all():
        user = n.user
        if user.company_id:
            chosen = [c for c in contacts if c.company_id == user.company_id and c.opt_in]
        else:
            chosen = [c for c in contacts if c.company_id is None and c.opt_in]
        links = [{"name": c.contact_name, "url": notify.wa_link(c.phone, n.body)}
                 for c in chosen if notify.wa_link(c.phone, n.body)]
        rows.append({"n": n, "contacts": chosen, "links": links, "sent": n.id in sent_ids})
    return render_template("whatsapp.html", rows=rows, contacts=contacts)


@bp.route("/whatsapp/mark-sent", methods=["POST"])
@roles_required("AUTHORITY")
def mark_whatsapp_sent():
    nid = request.form.get("nid")
    n = db.session.get(Notification, int(nid)) if nid and nid.isdigit() else None
    if n is None:
        abort(404)
    user = n.user
    contacts = ([c for c in WhatsappContact.query.filter_by(company_id=user.company_id).all()
                 if c.opt_in] if user.company_id else
                [c for c in WhatsappContact.query.filter_by(company_id=None).all() if c.opt_in])
    if not contacts:
        flash("Add a consented WhatsApp contact first.", "danger")
    elif Outbox.query.filter_by(notification_id=n.id, channel="WhatsApp").first():
        flash("Already marked as sent.", "info")
    else:
        _store_manual(n, contacts[0].phone)
        flash("Marked as sent on WhatsApp.", "success")
    return redirect(url_for("comms.whatsapp_desk"))


def _store_manual(n, phone):
    db.session.add(Outbox(channel="WhatsApp", to_address=phone, subject=n.template_code,
                          body=n.body, status="MANUAL-SENT", notification_id=n.id))
    log_event("WHATSAPP_MARKED_SENT", "notification", n.id, None, {"to": phone})
    db.session.commit()


@bp.route("/templates", methods=["GET", "POST"])
@roles_required("AUTHORITY")
def templates():
    from app.models import Settings
    keys = list(settings_service.TEMPLATES)
    settings_service.ensure_defaults()
    if request.method == "POST":
        for key in keys:
            row = db.session.get(Settings, key)
            if row and request.form.get(key) is not None:
                row.value = request.form[key]
        log_event("NOTIFY_TEMPLATES_UPDATED", "settings", None, None, {"keys": keys})
        db.session.commit()
        flash("Templates saved.", "success")
    values = {k: settings_service.template(k) for k in keys}
    return render_template("templates.html", values=values)
