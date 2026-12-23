"""Phase 4 tests: one pass and one fail per rule 7–12, job, inspections and RBAC."""
from datetime import date, datetime, time, timedelta
from app.extensions import db
from app.models import Flag, Inspection, Quota, Transaction
from app.services import rules
from tests.conftest import login, login_authority


def add_txn(app, no, owner, substance, qty, ttype, when, to=None, status="CONFIRMED"):
    with app.app_context():
        t = Transaction(txn_no=no, type=ttype, date_time=when, substance_id=substance,
                        quantity=qty, unit="g", owner_company_id=owner,
                        to_company_id=to, from_company_id=owner,
                        status=status, created_by=1)
        db.session.add(t)
        db.session.commit()
        return t.id


# Rule 7 — reciprocity
def test_rule7_pass(app, world):
    when = datetime.combine(date.today() - timedelta(days=10), time(9))
    sale_id = add_txn(app, "SALE-OK", world["c1_id"], world["sub_id"], 50, "SALE", when,
                      to=world["c2_id"])
    add_txn(app, "BUY-OK", world["c2_id"], world["sub_id"], 50, "PURCHASE",
            when + timedelta(days=1), to=world["c2_id"])
    with app.app_context():
        assert rules.check_reciprocity(db.session.get(Transaction, sale_id)).ok


def test_rule7_fail(app, world):
    sale_id = add_txn(app, "SALE-BAD", world["c1_id"], world["sub_id"], 50, "SALE",
                      datetime.combine(date.today() - timedelta(days=10), time(9)),
                      to=world["c2_id"])
    with app.app_context():
        assert not rules.check_reciprocity(db.session.get(Transaction, sale_id)).ok


# Rule 8 — stock variance
def test_rule8_pass(app, world):
    with app.app_context():
        assert rules.check_variance(world["c1_id"], world["sub_id"], 100).ok


def test_rule8_fail(app, world):
    with app.app_context():
        r = rules.check_variance(world["c1_id"], world["sub_id"], 130)
    assert not r.ok and "30.0%" in r.message


# Rule 9 — wastage
def test_rule9_pass(app, world):
    with app.app_context():
        r = rules.check_wastage(world["c1_id"], world["sub_id"],
                                date(2026, 1, 1), datetime.utcnow(), max_pct=10)
    assert r.ok


def test_rule9_fail(app, world):
    add_txn(app, "WASTE-9", world["c1_id"], world["sub_id"], 20, "WASTAGE",
            datetime.utcnow(), to=world["c1_id"])
    with app.app_context():
        r = rules.check_wastage(world["c1_id"], world["sub_id"],
                                date(2026, 1, 1), datetime.utcnow())
    assert not r.ok


# Rule 10 — structuring
def test_rule10_pass(app, world):
    with app.app_context():
        assert rules.check_structuring(world["c1_id"], world["sub_id"], datetime.utcnow()).ok


def test_rule10_fail(app, world):
    for i in range(3):
        add_txn(app, f"STRUCT-{i}", world["c1_id"], world["sub_id"], 95, "SALE",
                datetime.utcnow(), to=world["c2_id"])
    with app.app_context():
        assert not rules.check_structuring(world["c1_id"], world["sub_id"], datetime.utcnow()).ok


# Rule 11 — circular transfer
def test_rule11_pass(app, world):
    with app.app_context():
        assert rules.check_circular(world["c1_id"], world["c2_id"], world["sub_id"],
                                    datetime.utcnow()).ok


def test_rule11_fail(app, world):
    add_txn(app, "RETURN-11", world["c2_id"], world["sub_id"], 10, "SALE",
            datetime.utcnow(), to=world["c1_id"])
    with app.app_context():
        assert not rules.check_circular(world["c1_id"], world["c2_id"], world["sub_id"],
                                        datetime.utcnow()).ok


# Rule 12 — off hours
def test_rule12_pass(app, world):
    when = datetime.combine(date(2026, 12, 21), time(10))     # Monday 10:00
    with app.app_context():
        assert rules.check_off_hours(when).ok


def test_rule12_fail(app, world):
    when = datetime.combine(date(2026, 12, 21), time(2))      # Monday 02:00
    with app.app_context():
        r = rules.check_off_hours(when)
    assert not r.ok and r.severity == "LOW"


# Job and routes
def test_reciprocity_job_flags_once(app, world):
    add_txn(app, "JOB-SALE", world["c1_id"], world["sub_id"], 25, "SALE",
            datetime.utcnow() - timedelta(days=10), to=world["c2_id"])
    from app.jobs import reciprocity
    with app.app_context():
        first = reciprocity.run()
        assert first["flagged"] >= 1
        second = reciprocity.run()
        assert second["flagged"] == 0
        assert Flag.query.filter_by(code="RECIPROCITY_MISMATCH").first()


def test_auditor_inspection_raises_variance_flag(app, client, world):
    login(client, "aud@demo.local")
    r = client.post("/inspections/new", data={
        "company_id": str(world["c1_id"]), "date": date.today().isoformat(),
        f"count_{world['sub_id']}": "130", "findings": "Short count"}, follow_redirects=False)
    assert r.status_code == 302
    with app.app_context():
        assert Inspection.query.count() == 1
        assert Flag.query.filter_by(code="STOCK_VARIANCE").first()


def test_flag_workflow_is_authority_only(app, client, world):
    with app.app_context():
        flag = Flag(code="TEST", severity="LOW", entity_type="inspection", entity_id=1,
                    reason="test", status="OPEN", raised_by="SYSTEM")
        db.session.add(flag)
        db.session.commit()
        fid = flag.id
    login(client, "alpha@demo.local")
    assert client.post(f"/flags/{fid}").status_code == 403
    client.post("/logout")
    login_authority(client)
    r = client.post(f"/flags/{fid}", data={"status": "RESOLVED", "resolution_note": "checked"},
                    follow_redirects=True)
    assert b"Flag marked RESOLVED" in r.data
    with app.app_context():
        assert db.session.get(Flag, fid).status == "RESOLVED"


def test_quotas_are_scoped(app, client, world):
    login(client, "alpha@demo.local")
    assert client.get("/quotas").status_code == 200
    assert client.post("/quotas/new").status_code == 403
    client.post("/logout")
    login_authority(client)
    assert client.get("/quotas").status_code == 200
