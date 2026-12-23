"""Editable application settings and notification templates."""
from app.extensions import db


class Settings(db.Model):
    __tablename__ = "settings"
    key = db.Column(db.String(60), primary_key=True)
    value = db.Column(db.Text, nullable=False)
    value_type = db.Column(db.String(10), nullable=False, default="str")
    description = db.Column(db.String(300))
