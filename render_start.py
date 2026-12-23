"""Render.com startup: create tables, templates and synthetic demo data if empty."""
from app import create_app
from app.extensions import db
from app.models import Company
from app.services import settings_service

app = create_app()
with app.app_context():
    db.create_all()
    settings_service.ensure_defaults()
    if Company.query.count() == 0:
        import seed
        seed.run()
