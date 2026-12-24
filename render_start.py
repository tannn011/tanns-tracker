"""Render.com startup: create tables, templates and synthetic demo data if empty."""
from sqlalchemy import inspect, text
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
        # Phase 6: existing DBs miss totp_confirmed (create_all never alters tables).
        user_cols = [c["name"] for c in inspect(db.engine).get_columns("user")]
        if "totp_confirmed" not in user_cols:
            default = "false" if db.engine.dialect.name == "postgresql" else "0"
            db.session.execute(text(
                f'ALTER TABLE "user" ADD COLUMN totp_confirmed BOOLEAN NOT NULL DEFAULT {default}'))
            db.session.commit()
        settings_service.ensure_defaults()
        old = User.query.filter_by(email="tanush@demo.local").first()
        if old and not User.query.filter_by(email="kadamtanush99@gmail.com").first():
            old.email = "kadamtanush99@gmail.com"
            db.session.commit()
        main = User.query.filter_by(email="kadamtanush99@gmail.com").first()
        if main and not verify_password("Tann@0101", main.password_hash):
            main.password_hash = hash_password("Tann@0101")
            db.session.commit()
        # Tanush already enrolled his authenticator with the seeded secret.
        if main and main.totp_secret and not main.totp_confirmed:
            main.totp_confirmed = True
            db.session.commit()
        # Gauri's real demo login (seed change applied to pre-existing DBs).
        gauri_old = User.query.filter_by(email="gauri@demo.local").first()
        gauri_new = User.query.filter_by(email="gaurigore22@gmail.com").first()
        if gauri_old and not gauri_new:
            gauri_old.email = "gaurigore22@gmail.com"
            gauri_old.password_hash = hash_password("Gauri@0101")
            db.session.commit()


if __name__ == "__main__":
    main()
