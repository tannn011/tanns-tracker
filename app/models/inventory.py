"""Batches, transactions and the append-only stock ledger."""
from datetime import datetime
from sqlalchemy import CheckConstraint
from app.extensions import db

TXN_TYPES = ("MANUFACTURE", "PURCHASE", "SALE", "IMPORT", "EXPORT",
             "WASTAGE", "DESTRUCTION", "ADJUSTMENT")
TXN_STATUSES = ("PENDING", "CONFIRMED", "REJECTED", "FLAGGED")


class Batch(db.Model):
    __tablename__ = "batch"
    id = db.Column(db.Integer, primary_key=True)
    batch_no = db.Column(db.String(60), nullable=False, unique=True, index=True)
    substance_id = db.Column(db.Integer, db.ForeignKey("substance.id"), nullable=False)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False)
    mfg_date = db.Column(db.Date)
    expiry_date = db.Column(db.Date)
    quantity_made = db.Column(db.Float, nullable=False, default=0)
    status = db.Column(db.String(20), default="ACTIVE")

    substance = db.relationship("Substance")
    company = db.relationship("Company")


class Transaction(db.Model):
    __tablename__ = "txn"
    id = db.Column(db.Integer, primary_key=True)
    txn_no = db.Column(db.String(40), nullable=False, unique=True, index=True)
    type = db.Column(db.String(16), nullable=False)
    date_time = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    substance_id = db.Column(db.Integer, db.ForeignKey("substance.id"), nullable=False)
    batch_id = db.Column(db.Integer, db.ForeignKey("batch.id"))
    quantity = db.Column(db.Float, nullable=False)
    unit = db.Column(db.String(10), nullable=False, default="g")
    from_company_id = db.Column(db.Integer, db.ForeignKey("company.id"))
    to_company_id = db.Column(db.Integer, db.ForeignKey("company.id"))
    licence_used_id = db.Column(db.Integer, db.ForeignKey("licence.id"))
    counterparty_licence_id = db.Column(db.Integer, db.ForeignKey("licence.id"))
    status = db.Column(db.String(16), nullable=False, default="PENDING")
    remarks = db.Column(db.Text)
    created_by = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    owner_company_id = db.Column(db.Integer, db.ForeignKey("company.id"))
    references_txn_id = db.Column(db.Integer, db.ForeignKey("txn.id"))
    adjustment_reason = db.Column(db.Text)
    hash = db.Column(db.String(64))
    counterparty_txn_id = db.Column(db.Integer, db.ForeignKey("txn.id"))
    counterparty_confirmed_at = db.Column(db.DateTime)
    witness_by = db.Column(db.Integer, db.ForeignKey("user.id"))
    witness_note = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    substance = db.relationship("Substance")
    batch = db.relationship("Batch")
    from_company = db.relationship("Company", foreign_keys=[from_company_id])
    to_company = db.relationship("Company", foreign_keys=[to_company_id])
    licence_used = db.relationship("Licence", foreign_keys=[licence_used_id])
    counterparty_licence = db.relationship("Licence", foreign_keys=[counterparty_licence_id])
    owner = db.relationship("Company", foreign_keys=[owner_company_id])
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_txn_qty"),
        CheckConstraint("type IN %s" % str(TXN_TYPES), name="ck_txn_type"),
        CheckConstraint("status IN %s" % str(TXN_STATUSES), name="ck_txn_status"),
    )


class StockLedger(db.Model):
    """Append-only: corrections are new ADJUSTMENT rows, never updates."""
    __tablename__ = "stock_ledger"
    id = db.Column(db.Integer, primary_key=True)
    company_id = db.Column(db.Integer, db.ForeignKey("company.id"), nullable=False)
    substance_id = db.Column(db.Integer, db.ForeignKey("substance.id"), nullable=False)
    txn_id = db.Column(db.Integer, db.ForeignKey("txn.id"), nullable=False)
    opening = db.Column(db.Float, nullable=False, default=0)
    change = db.Column(db.Float, nullable=False, default=0)
    closing = db.Column(db.Float, nullable=False, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    company = db.relationship("Company")
    substance = db.relationship("Substance")
    txn = db.relationship("Transaction")
