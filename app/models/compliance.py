"""Flags, notifications, inspections, audit log and report exports."""
from datetime import datetime
from sqlalchemy import CheckConstraint, UniqueConstraint
from app.extensions import db

FLAG_SEVERITIES = ("LOW", "MEDIUM", "HIGH")
FLAG_STATUSES = ("OPEN", "UNDER_REVIEW", "RESOLVED", "ESCALATED")
CHANNELS = ("IN_APP", "EMAIL", "WHATSAPP", "SMS")
NOTIFY_STATUSES = ("QUEUED", "SENT", "DELIVERED", "FAILED", "RETRYING")


class Flag(db.Model):
    __tablename__ = "flag"
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), nullable=False, index=True)
    severity = db.Column(db.String(10), nullable=False, default="MEDIUM")
    entity_type = db.Column(db.String(30), nullable=False)
    entity_id = db.Column(db.Integer, nullable=False)
    reason = db.Column(db.Text)
    status = db.Column(db.String(16), nullable=False, default="OPEN")
    raised_by = db.Column(db.String(40), default="SYSTEM")
    resolved_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    resolution_note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    __table_args__ = (
        CheckConstraint("severity IN %s" % str(FLAG_SEVERITIES), name="ck_flag_severity"),
        CheckConstraint("status IN %s" % str(FLAG_STATUSES), name="ck_flag_status"),
    )


class Notification(db.Model):
    __tablename__ = "notification"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    channel = db.Column(db.String(12), nullable=False, default="IN_APP")
    template_code = db.Column(db.String(60))
    body = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(12), nullable=False, default="QUEUED")
    attempts = db.Column(db.Integer, default=0, nullable=False)
    acknowledged_at = db.Column(db.DateTime)
    escalation_level = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    user = db.relationship("User")
    __table_args__ = (
        CheckConstraint("channel IN %s" % str(CHANNELS), name="ck_notif_channel"),
        CheckConstraint("status IN %s" % str(NOTIFY_STATUSES), name="ck_notif_status"),
    )


class Inspection(db.Model):
    __tablename__ = "inspection"
    id = db.Column(db.Integer, primary_key=True)
    auditor_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False)
    date = db.Column(db.Date, nullable=False)
    physical_count_json = db.Column(db.Text)
    variance_json = db.Column(db.Text)
    findings = db.Column(db.Text)


class AlertFlag(db.Model):
    """Dedup ledger: one alert per (licence, cycle, threshold)."""
    __tablename__ = "alert_flag"
    id = db.Column(db.Integer, primary_key=True)
    scope_type = db.Column(db.String(20), nullable=False)
    scope_id = db.Column(db.Integer, nullable=False)
    cycle = db.Column(db.Integer, default=1, nullable=False)
    threshold_key = db.Column(db.String(40), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    __table_args__ = (UniqueConstraint("scope_type", "scope_id", "cycle", "threshold_key",
                                       name="uq_alert_flag"),)


class Outbox(db.Model):
    """Transport log for email/SMS/WhatsApp messages, including mock mode."""
    __tablename__ = "outbox"
    id = db.Column(db.Integer, primary_key=True)
    channel = db.Column(db.String(12), nullable=False)
    to_address = db.Column(db.String(160), nullable=False)
    subject = db.Column(db.String(200))
    body = db.Column(db.Text)
    status = db.Column(db.String(20), default="MOCK-STORED", nullable=False)
    error = db.Column(db.Text)
    notification_id = db.Column(db.Integer, db.ForeignKey("notification.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class RuleResult(db.Model):
    """Explainable outcome of every rule evaluated for a transaction."""
    __tablename__ = "rule_result"
    id = db.Column(db.Integer, primary_key=True)
    txn_id = db.Column(db.Integer, db.ForeignKey("txn.id"), nullable=False)
    code = db.Column(db.String(40), nullable=False)
    ok = db.Column(db.Boolean, nullable=False)
    severity = db.Column(db.String(10), default="LOW")
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class AuditLog(db.Model):
    __tablename__ = "audit_log"
    id = db.Column(db.Integer, primary_key=True)
    ts = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    actor_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    action = db.Column(db.String(60), nullable=False)
    entity = db.Column(db.String(40))
    entity_id = db.Column(db.Integer)
    before_json = db.Column(db.Text)
    after_json = db.Column(db.Text)
    ip = db.Column(db.String(45))
    prev_hash = db.Column(db.String(64))
    hash = db.Column(db.String(64), nullable=False)


class ReportExport(db.Model):
    __tablename__ = "report_export"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    report_type = db.Column(db.String(40), nullable=False)
    format = db.Column(db.String(10), nullable=False)
    filters_json = db.Column(db.Text)
    sha256 = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
