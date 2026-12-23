"""Click-to-chat WhatsApp contacts carried forward from v1 (Phase 5 wires sending)."""
from datetime import datetime
from app.extensions import db


class WhatsappContact(db.Model):
    __tablename__ = "whatsapp_contact"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), unique=True)
    contact_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    opt_in = db.Column(db.Boolean, default=False, nullable=False)
    notes = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    company = db.relationship("Company")
