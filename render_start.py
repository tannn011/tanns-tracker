"""Render.com startup: create tables, templates and synthetic demo data if empty."""
from sqlalchemy import inspect, text
from app import create_app
from app.extensions import db
from app.models import Authority, Company, Licence, User, WhatsappContact
from app.security import hash_password, verify_password
from app.services import settings_service


def _ensure_named_demo_companies():
    """Named v1 demo holders with soon-expiring licences + WhatsApp contacts.

    Idempotent: only creates companies that are missing (pre-existing DBs
    seeded before these holders existed get them on deploy).
    """
    from datetime import date, timedelta
    named_demo = [
        ("Ketana Pharma Labs", "Plot 14, Demo Industrial Estate, Demo City",
         "Maharashtra", "Demo City", "Ketana", "ketana@demo.local",
         "+917709749015", "MANUFACTURE", 18),
        ("Pratiksha Medical Institute & Hospital", "Demo Campus Road, Demo City",
         "Maharashtra", "Demo City", "Pratiksha", "pratiksha@demo.local",
         "+919156901653", "HOSPITAL_PHARMACY", 32),
        ("Tushar Lifesciences Distributors", "Warehouse 7, Demo Logistics Park",
         "Karnataka", "Demo City", "Tushar", "tushar@demo.local",
         "+918459493277", "POSSESSION_SALE", 45),
        ("Akanksha Jadhav", "Demo Campus Road, Demo City",
         "Maharashtra", "Demo City", "Akanksha Jadhav", "akanksha@demo.local",
         "+918624032192", "IMPORT", 60),
    ]
    authority = Authority.query.first()
    today = date.today()
    for idx, (cname, addr, state, district, contact, email, phone, cat, days) in enumerate(named_demo):
        existing = Company.query.filter_by(name=cname).first()
        if existing:
            # Correct placeholder numbers on pre-existing DBs to the real ones.
            crow = WhatsappContact.query.filter_by(
                company_id=existing.id, contact_name=contact).first()
            if crow is not None and crow.phone != phone:
                crow.phone = phone
            cuser = User.query.filter_by(email=email).first()
            if cuser is not None and cuser.phone != phone:
                cuser.phone = phone
            db.session.commit()
            continue
        comp = Company(name=cname, address=addr, state=state, district=district,
                       contact_person=contact, gst_or_cin=f"DEMO-GST-9{idx:03d}")
        db.session.add(comp)
        db.session.flush()
        if not User.query.filter_by(email=email).first():
            db.session.add(User(name=contact, email=email, phone=phone, role="COMPANY",
                                company_id=comp.id, password_hash=hash_password("Demo@1234")))
        db.session.add(WhatsappContact(company_id=comp.id, contact_name=contact,
                                       phone=phone, opt_in=True,
                                       notes="Number from local model (v1 demo)"))
        if authority:
            db.session.add(Licence(
                licence_no=f"SYN-LIC-90{idx + 1:02d}", company_id=comp.id,
                issuing_authority_id=authority.id, category=cat, status="EXPIRING",
                issue_date=today - timedelta(days=330),
                valid_from=today - timedelta(days=320),
                valid_to=today + timedelta(days=days),
                conditions_text="Synthetic conditions - verify text"))
        db.session.commit()

    # Staff WhatsApp contacts (company_id=None), numbers from the v1 local model.
    for sname, sphone in [("Gaurav", "+918010642018"), ("Gauri", "+919960768135"),
                          ("Akshay", "+918262949201"), ("Revan", "+918999962420")]:
        row = WhatsappContact.query.filter_by(company_id=None, contact_name=sname).first()
        if row is None:
            db.session.add(WhatsappContact(company_id=None, contact_name=sname,
                                           phone=sphone, opt_in=True,
                                           notes="Number from local model (v1 demo)"))
        elif row.phone != sphone:
            row.phone = sphone
    db.session.commit()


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
        _ensure_named_demo_companies()
        from app.services.expiry_job import run as expiry_run
        expiry_run()


if __name__ == "__main__":
    main()
