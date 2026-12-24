"""Identity and organisation models."""
from datetime import datetime
from flask_login import UserMixin
from sqlalchemy import CheckConstraint
from app.extensions import db

ROLES = ("AUTHORITY", "COMPANY", "AUDITOR")


class Company(db.Model):
    __tablename__ = "company"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False, unique=True)
    address = db.Column(db.String(300), nullable=False)
    state = db.Column(db.String(80), nullable=False)
    district = db.Column(db.String(80), nullable=False)
    contact_person = db.Column(db.String(120), nullable=False)
    gst_or_cin = db.Column(db.String(40))           # placeholder identifier for the demo
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    users = db.relationship("User", back_populates="company")


class Authority(db.Model):
    __tablename__ = "authority"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    level = db.Column(db.String(10), nullable=False)          # CENTRAL | STATE
    jurisdiction_state = db.Column(db.String(80), nullable=False)
    __table_args__ = (CheckConstraint("level IN ('CENTRAL','STATE')", name="ck_authority_level"),)


class User(UserMixin, db.Model):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=False, unique=True, index=True)
    phone = db.Column(db.String(30))
    role = db.Column(db.String(10), nullable=False)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"))
    password_hash = db.Column(db.String(100), nullable=False)  # bcrypt
    totp_secret = db.Column(db.String(64))                     # mandatory for AUTHORITY
    totp_confirmed = db.Column(db.Boolean, default=False, nullable=False)  # True once setup completed
    is_active_flag = db.Column("is_active", db.Boolean, default=True, nullable=False)
    failed_logins = db.Column(db.Integer, default=0, nullable=False)
    locked_until = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    company = db.relationship("Company", back_populates="users")
    __table_args__ = (
        CheckConstraint("role IN ('AUTHORITY','COMPANY','AUDITOR')", name="ck_user_role"),
        CheckConstraint("(role='COMPANY' AND company_id IS NOT NULL) OR "
                        "(role<>'COMPANY' AND company_id IS NULL)", name="ck_user_company"),
    )

    @property
    def is_active(self):
        return bool(self.is_active_flag)

    @property
    def is_locked(self):
        return self.locked_until is not None and self.locked_until > datetime.utcnow()
