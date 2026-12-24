"""
Synthetic seed for Phase 1. Fixed Faker seed; every record is fictional.
Run from v2/:  python seed.py
"""
import base64
import hashlib
import random
from datetime import date, datetime, timedelta

from faker import Faker

from app import create_app
from app.config import Config
from app.extensions import db
from app.models import (Authority, Batch, Company, Flag, Licence, LicenceSubstance,
                        Notification, Outbox, Quota, Renewal, Settings, StockLedger,
                        Substance, Transaction, User, WhatsappContact)
from app.security import hash_password
from app.services import audit_service, settings_service
from app.services.audit_service import log_event

fake = Faker("en_IN")
Faker.seed(2026)
random.seed(2026)
PWD = "Demo@1234"
MAIN_PWD = "Tann@0101"
GAURI_PWD = "Gauri@0101"
TODAY = date.today()

# Threshold figures are seed data only: verify against the current NDPS notification.
SUBSTANCES = [
    ("Morphine sulphate", "Morphine sulphate BP", "narcotic", "g", 5, 500),
    ("Codeine phosphate", "Codeine phosphate BP", "narcotic", "g", 10, 1000),
    ("Methadone hydrochloride", "Methadone HCl BP", "narcotic", "g", 5, 500),
    ("Fentanyl citrate", "Fentanyl citrate BP", "narcotic", "mg", 2, 200),
    ("Buprenorphine hydrochloride", "Buprenorphine HCl BP", "psychotropic", "mg", 2, 200),
    ("Pethidine hydrochloride", "Pethidine HCl BP", "narcotic", "g", 5, 500),
]
CATEGORIES = ["MANUFACTURE", "POSSESSION_SALE", "IMPORT", "EXPORT", "HOSPITAL_PHARMACY"]
INBOUND = ("MANUFACTURE", "PURCHASE", "IMPORT", "ADJUSTMENT")
OUTBOUND = ("SALE", "EXPORT", "WASTAGE", "DESTRUCTION")
TXN_TYPES = INBOUND + OUTBOUND
STATES = ["Maharashtra", "Karnataka", "Gujarat", "Tamil Nadu", "Delhi", "West Bengal"]


def d(days):
    return TODAY + timedelta(days=days)


def totp_for(email):
    """Deterministic base32 secret so demos survive a reseed."""
    return base64.b32encode(hashlib.sha256(email.encode()).digest()[:20]).decode().rstrip("=")


def run():
    app = create_app(Config)
    with app.app_context():
        db.drop_all()
        db.create_all()
        settings_service.ensure_defaults()

        authorities = [
            Authority(name="Narcotics Commissioner's Office (synthetic)", level="CENTRAL",
                      jurisdiction_state="All-India (fictional)"),
            Authority(name="State Drugs Controller (synthetic)", level="STATE",
                      jurisdiction_state="Maharashtra (fictional)"),
        ]
        db.session.add_all(authorities)
        db.session.flush()

        substances = [Substance(inn_name=name, salt_form=salt, category=cat, unit=unit,
                                small_quantity=small, commercial_quantity=commercial,
                                threshold_note="verify against current NDPS notification")
                      for name, salt, cat, unit, small, commercial in SUBSTANCES]
        db.session.add_all(substances)
        db.session.flush()

        companies = []
        for i in range(12):
            state = STATES[i % len(STATES)]
            companies.append(Company(
                name=f"{fake.company()} (Synthetic {i + 1:02d})", address=fake.address(),
                state=state, district=fake.city(), contact_person=fake.name(),
                gst_or_cin=f"DEMO-GST-{i + 1:04d}"))
        db.session.add_all(companies)
        db.session.flush()

        named = [("Tanush Kadam", "kadamtanush99@gmail.com"), ("Revan", "revan@demo.local"),
                 ("Gaurav", "gaurav@demo.local"), ("Gauri", "gaurigore22@gmail.com"),
                 ("Akshay", "akshay@demo.local")]
        for name, email in named:
            pwd = MAIN_PWD if email == "kadamtanush99@gmail.com" else GAURI_PWD if email == "gaurigore22@gmail.com" else PWD
            db.session.add(User(name=name, email=email, phone=fake.phone_number(),
                                role="AUTHORITY", password_hash=hash_password(pwd),
                                totp_secret=totp_for(email)))
        db.session.add(User(name="Auditor (synthetic)", email="auditor@demo.local",
                            phone=fake.phone_number(), role="AUDITOR",
                            password_hash=hash_password(PWD)))
        company_users = {}
        for i, company in enumerate(companies):
            email = f"company{i + 1:02d}@demo.local"
            db.session.add(User(
                name=company.contact_person, email=email, phone=fake.phone_number(),
                role="COMPANY", company_id=company.id, password_hash=hash_password(PWD)))
        db.session.flush()
        company_users = {u.company_id: u for u in User.query.filter_by(role="COMPANY").all()}

        db.session.add_all([
            WhatsappContact(company_id=c.id, contact_name=c.contact_person,
                            phone=f"+91000{i + 100:06d}", opt_in=True,
                            notes="SYNTHETIC number - replace locally")
            for i, c in enumerate(companies)
        ])

        licences = []
        for i in range(40):
            company = companies[i % len(companies)]
            offset = random.choice([-30, -5, 7, 20, 45, 75, 120, 200, 400])
            category = CATEGORIES[i % len(CATEGORIES)]
            status = "ACTIVE" if offset > 90 else ("EXPIRING" if offset >= 0 else "EXPIRED")
            if i in (7, 19):
                status = "SUSPENDED"
            if i == 25:
                status = "CANCELLED"
            if i == 31:
                status = "RENEWAL_PENDING"
            lic = Licence(licence_no=f"SYN-LIC-{i + 1:04d}", company_id=company.id,
                          issuing_authority_id=authorities[i % 2].id, category=category,
                          status=status, issue_date=d(-400), valid_from=d(-390),
                          valid_to=d(offset), conditions_text="Synthetic conditions - verify text")
            db.session.add(lic)
            db.session.flush()
            licences.append(lic)
            for sub in random.sample(substances, random.randint(1, 3)):
                db.session.add(LicenceSubstance(
                    licence_id=lic.id, substance_id=sub.id,
                    annual_limit=random.randint(500, 5000),
                    possession_limit=random.randint(100, 1000)))

        # One synthetic renewal application for the demo workflow.
        first_lic = licences[0]
        db.session.add(Renewal(licence_id=first_lic.id, requested_validity=d(730),
                               stage="SUBMITTED", remarks="Synthetic renewal application"))

        year = TODAY.year
        for company in companies:
            for sub in substances:
                db.session.add(Quota(company_id=company.id, substance_id=sub.id,
                                     period_year=year, allotted_qty=random.randint(1000, 8000),
                                     allotting_authority_id=authorities[1].id,
                                     note="Synthetic allotment"))
        db.session.flush()

        batches = []
        for i, lic in enumerate(licences):
            sub = substances[i % len(substances)]
            b = Batch(batch_no=f"SYN-BAT-{i + 1:05d}", substance_id=sub.id,
                      company_id=lic.company_id, mfg_date=d(-300), expiry_date=d(365),
                      quantity_made=random.randint(500, 5000), status="ACTIVE")
            db.session.add(b)
            batches.append(b)
        db.session.flush()

        balances = {}
        authority_id = User.query.filter_by(email="kadamtanush99@gmail.com").first().id
        for i in range(400):
            lic = random.choice(licences)
            sub = random.choice(substances)
            ttype = random.choice(TXN_TYPES)
            qty = round(random.uniform(1, 200), 2)
            owner = lic.company
            counterparty = random.choice([c for c in companies if c.id != owner.id])
            when = datetime.combine(d(-random.randint(0, 180)), datetime.min.time())
            status = random.choices(["CONFIRMED", "FLAGGED", "PENDING"], [85, 10, 5])[0]
            remarks = "synthetic movement"
            if i == 0:                                # deliberate quota-breach record
                qty, remarks = 900, "DELIBERATE: quota breach example"
                status = "FLAGGED"
            if i == 1:                                # deliberate reciprocity mismatch
                remarks = "DELIBERATE: unconfirmed reciprocity example"
                status = "FLAGGED"
            txn = Transaction(
                txn_no=f"SYN-TXN-{i + 1:06d}", type=ttype, date_time=when,
                substance_id=sub.id, batch_id=random.choice(batches).id, quantity=qty,
                unit=sub.unit,
                from_company_id=owner.id if ttype in INBOUND else counterparty.id,
                to_company_id=counterparty.id if ttype in OUTBOUND else owner.id,
                licence_used_id=lic.id, status=status, remarks=remarks,
                created_by=company_users[owner.id].id, owner_company_id=owner.id,
                hash="pending-phase3")
            db.session.add(txn)
            db.session.flush()
            delta = qty if ttype in INBOUND else -qty
            key = (owner.id, sub.id)
            opening = balances.get(key, 0)
            closing = opening + delta
            balances[key] = closing
            db.session.add(StockLedger(company_id=owner.id, substance_id=sub.id,
                                       txn_id=txn.id, opening=opening, change=delta,
                                       closing=closing))

        db.session.add(Flag(code="SEED_EXAMPLE", severity="LOW", entity_type="licence",
                            entity_id=licences[0].id, reason="Synthetic example flag",
                            status="OPEN", raised_by="SYSTEM"))

        # Named demo holders (from the v1 local model) with licences expiring
        # soon, so the WhatsApp desk shows renewal messages for them.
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
        for idx, (cname, addr, state, district, contact, email, phone, cat, days) in enumerate(named_demo):
            comp = Company(name=cname, address=addr, state=state, district=district,
                           contact_person=contact, gst_or_cin=f"DEMO-GST-9{idx:03d}")
            db.session.add(comp)
            db.session.flush()
            companies.append(comp)
            db.session.add(User(name=contact, email=email, phone=phone, role="COMPANY",
                                company_id=comp.id, password_hash=hash_password(PWD)))
            db.session.add(WhatsappContact(company_id=comp.id, contact_name=contact,
                                           phone=phone, opt_in=True,
                                           notes="Number from local model (v1 demo)"))
            lic = Licence(licence_no=f"SYN-LIC-90{idx + 1:02d}", company_id=comp.id,
                          issuing_authority_id=authorities[idx % 2].id, category=cat,
                          status="EXPIRING", issue_date=d(-330), valid_from=d(-320),
                          valid_to=d(days), conditions_text="Synthetic conditions - verify text")
            db.session.add(lic)
            db.session.flush()
            licences.append(lic)
            db.session.add(LicenceSubstance(licence_id=lic.id, substance_id=substances[0].id,
                                            annual_limit=5000, possession_limit=500))
        db.session.flush()
        log_event("SEED_V2_PHASE1", "system", None, None,
                  {"companies": len(companies), "licences": len(licences),
                   "transactions": 400, "generated_on": str(TODAY)}, actor_id=authority_id,
                  commit=True)

        print("\n" + "=" * 66)
        print(" ALL DATA IS SYNTHETIC - FOR ACADEMIC DEMONSTRATION")
        print("=" * 66)
        print(f" 2 authorities | {len(companies)} companies | {len(licences)} licences | 400 transactions")
        print(f" Password for every demo account: {PWD}")
        print(" Authority TOTP secrets (add to an authenticator app):")
        for name, email in named:
            print(f"   {name:15s} {email:24s} {totp_for(email)}")
        print("=" * 66 + "\n")


if __name__ == "__main__":
    run()
