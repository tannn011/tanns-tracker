"""Test fixtures: in-memory DB, synthetic world, no long-lived app context during requests."""
from datetime import date, datetime
import pyotp
import pytest
from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import (Authority, Company, Licence, LicenceSubstance, Quota,
                        StockLedger, Substance, Transaction, User, WhatsappContact)
from app.security import hash_password

TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"


@pytest.fixture
def app():
    application = create_app(TestConfig)
    with application.app_context():
        db.create_all()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def world(app):
    with app.app_context():
        auth = Authority(name="Test Authority", level="STATE", jurisdiction_state="Test")
        db.session.add(auth)
        db.session.flush()
        c1 = Company(name="Alpha Synthetic", address="A", state="MH", district="Pune",
                     contact_person="A One", gst_or_cin="SYN-1")
        c2 = Company(name="Beta Synthetic", address="B", state="MH", district="Pune",
                     contact_person="B Two", gst_or_cin="SYN-2")
        db.session.add_all([c1, c2])
        db.session.flush()
        officer = User(name="Officer", email="officer@demo.local", role="AUTHORITY",
                       password_hash=hash_password("Demo@1234"), totp_secret=TOTP_SECRET)
        company_user = User(name="Alpha User", email="alpha@demo.local", role="COMPANY",
                            company_id=c1.id, password_hash=hash_password("Demo@1234"))
        auditor = User(name="Auditor", email="aud@demo.local", role="AUDITOR",
                       password_hash=hash_password("Demo@1234"))
        db.session.add_all([officer, company_user, auditor])
        db.session.add(Licence(licence_no="T-1", company_id=c1.id,
                               issuing_authority_id=auth.id, category="MANUFACTURE",
                               status="ACTIVE", issue_date=date(2026, 1, 1),
                               valid_from=date(2026, 1, 1), valid_to=date(2028, 1, 1)))
        db.session.add(Licence(licence_no="T-2", company_id=c2.id,
                               issuing_authority_id=auth.id, category="POSSESSION_SALE",
                               status="ACTIVE", issue_date=date(2026, 1, 1),
                               valid_from=date(2026, 1, 1), valid_to=date(2028, 1, 1)))
        db.session.flush()
        sub = Substance(inn_name="Test morphine", salt_form="Morphine sulphate",
                        category="narcotic", unit="g")
        sub2 = Substance(inn_name="Test codeine", salt_form="Codeine phosphate",
                         category="narcotic", unit="g")
        db.session.add_all([sub, sub2])
        db.session.flush()
        lic1 = Licence.query.filter_by(licence_no="T-1").first()
        lic2 = Licence.query.filter_by(licence_no="T-2").first()
        db.session.add(LicenceSubstance(licence_id=lic1.id, substance_id=sub.id,
                                        annual_limit=1000, possession_limit=500))
        db.session.add(LicenceSubstance(licence_id=lic2.id, substance_id=sub.id,
                                        annual_limit=1000, possession_limit=500))
        for company in (c1, c2):
            db.session.add(Quota(company_id=company.id, substance_id=sub.id,
                                 period_year=date.today().year, allotted_qty=1000,
                                 allotting_authority_id=auth.id))
        seed_txn = Transaction(txn_no="T-SEED", type="MANUFACTURE", date_time=datetime(2026, 6, 1),
                               substance_id=sub.id, quantity=100, unit="g",
                               owner_company_id=c1.id, licence_used_id=lic1.id,
                               from_company_id=c1.id, to_company_id=c1.id,
                               status="CONFIRMED", created_by=officer.id)
        db.session.add(seed_txn)
        db.session.flush()
        db.session.add(StockLedger(company_id=c1.id, substance_id=sub.id,
                                   txn_id=seed_txn.id, opening=0, change=100, closing=100))
        db.session.add(WhatsappContact(company_id=c1.id, contact_name="Alpha Contact",
                                       phone="+919876543210", opt_in=True))
        db.session.commit()
        return {"auth": auth, "c1": c1, "c2": c2, "officer": officer,
                "company_user": company_user, "auditor": auditor,
                "officer_id": officer.id, "company_user_id": company_user.id,
                "auth_id": auth.id, "c1_id": c1.id, "c2_id": c2.id,
                "sub": sub, "sub2": sub2, "lic1": lic1, "lic2": lic2,
                "sub_id": sub.id, "sub2_id": sub2.id,
                "lic1_id": lic1.id, "lic2_id": lic2.id,
                "seed_txn_id": seed_txn.id, "totp_secret": TOTP_SECRET}


def login(client, email, password="Demo@1234"):
    return client.post("/login", data={"email": email, "password": password},
                       follow_redirects=False)


def login_authority(client, email="officer@demo.local", password="Demo@1234"):
    r = login(client, email, password)
    loc = r.headers.get("Location", "")
    path = "/totp/verify" if "/totp/verify" in loc else "/totp/setup"
    return client.post(path, data={"code": pyotp.TOTP(TOTP_SECRET).now()},
                       follow_redirects=False)
