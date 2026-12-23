"""Render.com startup: create tables, templates and synthetic demo data if empty."""
from sqlalchemy import inspect
from app import create_app
from app.extensions import db
from app.models import Company
from app.services import settings_service


def main():
    app = create_app()
    with app.app_context():
        tables = inspect(db.engine).get_table_names()
        need_seed = "company" not in tables or Company.query.count() == 0

    if need_seed:
        import seed                              # creates tables + synthetic data + settings
        seed.run()

    with app.app_context():
        db.create_all()
        settings_service.ensure_defaults()


if __name__ == "__main__":
    main()
