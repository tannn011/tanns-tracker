"""Render.com startup: create tables, templates and synthetic demo data if empty."""
from sqlalchemy import inspect
from app import create_app
from app.extensions import db
from app.models import Company, User
from app.security import hash_password, verify_password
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
        old = User.query.filter_by(email="tanush@demo.local").first()
        if old and not User.query.filter_by(email="kadamtanush99@gmail.com").first():
            old.email = "kadamtanush99@gmail.com"
            db.session.commit()
        main = User.query.filter_by(email="kadamtanush99@gmail.com").first()
        if main and not verify_password("Tann@0101", main.password_hash):
            main.password_hash = hash_password("Tann@0101")
            db.session.commit()


if __name__ == "__main__":
    main()
