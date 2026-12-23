"""Licences, substance limits, quotas and renewal workflow."""
from datetime import datetime
from sqlalchemy import CheckConstraint, UniqueConstraint
from app.extensions import db

LICENCE_CATEGORIES = ("MANUFACTURE", "POSSESSION_SALE", "IMPORT", "EXPORT", "HOSPITAL_PHARMACY")
LICENCE_STATUSES = ("DRAFT", "ACTIVE", "EXPIRING", "EXPIRED", "SUSPENDED",
                    "CANCELLED", "RENEWAL_PENDING")
RENEWAL_STAGES = ("SUBMITTED", "SCRUTINY", "QUERY_RAISED", "QUERY_REPLIED",
                  "APPROVED", "REJECTED")


class Licence(db.Model):
    __tablename__ = "licence"
    id = db.Column(db.Integer, primary_key=True)
    licence_no = db.Column(db.String(60), nullable=False, unique=True, index=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False)
    issuing_authority_id = db.Column(db.Integer, db.ForeignKey("authority.id"), nullable=False)
    category = db.Column(db.String(24), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="DRAFT")
    issue_date = db.Column(db.Date, nullable=False)
    valid_from = db.Column(db.Date, nullable=False)
    valid_to = db.Column(db.Date, nullable=False)
    conditions_text = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    company = db.relationship("Company")
    authority = db.relationship("Authority")
    covered = db.relationship("LicenceSubstance", cascade="all, delete-orphan")
    __table_args__ = (
        CheckConstraint("valid_to > valid_from", name="ck_licence_dates"),
        CheckConstraint("category IN %s" % str(LICENCE_CATEGORIES), name="ck_licence_category"),
        CheckConstraint("status IN %s" % str(LICENCE_STATUSES), name="ck_licence_status"),
    )


class Quota(db.Model):
    __tablename__ = "quota"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False)
    substance_id = db.Column(db.Integer, db.ForeignKey("substance.id"), nullable=False)
    period_year = db.Column(db.Integer, nullable=False)
    allotted_qty = db.Column(db.Float, nullable=False)
    allotting_authority_id = db.Column(db.Integer, db.ForeignKey("authority.id"))
    note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    company = db.relationship("Company")
    substance = db.relationship("Substance")
    __table_args__ = (
        CheckConstraint("allotted_qty > 0", name="ck_quota_qty"),
        UniqueConstraint("company_id", "substance_id", "period_year", name="uq_quota_period"),
    )


class Renewal(db.Model):
    __tablename__ = "renewal"
    id = db.Column(db.Integer, primary_key=True)
    licence_id = db.Column(db.Integer, db.ForeignKey("licence.id"), nullable=False)
    applied_on = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    requested_validity = db.Column(db.Date)
    stage = db.Column(db.String(20), nullable=False, default="SUBMITTED")
    remarks = db.Column(db.Text)
    decided_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    decided_on = db.Column(db.DateTime)
    query_text = db.Column(db.Text)
    attachment_path = db.Column(db.String(300))
    licence = db.relationship("Licence")
    __table_args__ = (CheckConstraint("stage IN %s" % str(RENEWAL_STAGES), name="ck_renewal_stage"),)
