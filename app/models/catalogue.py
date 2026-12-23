"""Substance catalogue and the substances covered by each licence."""
from sqlalchemy import CheckConstraint, UniqueConstraint
from app.extensions import db


class Substance(db.Model):
    __tablename__ = "substance"
    id = db.Column(db.Integer, primary_key=True)
    inn_name = db.Column(db.String(120), nullable=False, unique=True)
    salt_form = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(30), nullable=False)   # narcotic | psychotropic | controlled
    unit = db.Column(db.String(10), nullable=False, default="g")
    small_quantity = db.Column(db.Float)
    commercial_quantity = db.Column(db.Float)
    # Threshold figures are seed data: verify against the current NDPS notification.
    threshold_note = db.Column(db.String(200), default="verify against current NDPS notification")
    __table_args__ = (CheckConstraint(
        "category IN ('narcotic','psychotropic','controlled_substance')",
        name="ck_substance_category"),)


class LicenceSubstance(db.Model):
    __tablename__ = "licence_substance"
    id = db.Column(db.Integer, primary_key=True)
    licence_id = db.Column(db.Integer, db.ForeignKey("licence.id"), nullable=False)
    substance_id = db.Column(db.Integer, db.ForeignKey("substance.id"), nullable=False)
    annual_limit = db.Column(db.Float)
    possession_limit = db.Column(db.Float)

    substance = db.relationship("Substance")
    __table_args__ = (UniqueConstraint("licence_id", "substance_id", name="uq_licence_substance"),)
