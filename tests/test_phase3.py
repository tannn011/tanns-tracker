"""Phase 3 acceptance tests: one pass and one fail per rule, plus RBAC and rule 15."""
from datetime import date
from app.extensions import db
from app.models import (Company, Licence, LicenceSubstance, StockLedger, Substance,
                        Transaction)
from app.services import rules
from tests.conftest import login, login_authority


def ev(app, world, *, lic_id=None, sub_id=None, qty=50, ttype="SALE",
       counterparty_id=None, cp_lic_id=None, override=False):
    with app.app_context():
        lic = db.session.get(Licence, lic_id or world["lic1_id"])
        sub = db.session.get(Substance, sub_id or world["sub_id"])
        cp = db.session.get(Company, counterparty_id) if counterparty_id else None
        cp_lic = db.session.get(Licence, cp_lic_id) if cp_lic_id else None
        return rules.evaluate(lic, sub, qty, ttype, date.today(),
                              counterparty=cp, counterparty_licence=cp_lic, override=override)


def codes(results):
    return {r.code: r for r in results}


def set_balance(app, world, closing=2000, limit=5000):
    """Give the quota tests room: no stock or possession interference."""
    with app.app_context():
        row = (StockLedger.query.filter_by(company_id=world["c1_id"],
                                           substance_id=world["sub_id"])
               .order_by(StockLedger.id.desc()).first())
        row.closing = closing
        ls = LicenceSubstance.query.filter_by(licence_id=world["lic1_id"],
                                              substance_id=world["sub_id"]).first()
        ls.possession_limit = limit
        db.session.commit()


# Rule 1 — LICENCE_VALID_AT_TXN
def test_rule1_pass(app, world):
    results, verdict, _ = ev(app, world)
    assert codes(results)["LICENCE_VALID_AT_TXN"].ok and verdict != "BLOCK"


def test_rule1_fail(app, world):
    with app.app_context():
        lic = db.session.get(Licence, world["lic1_id"])
        lic.status = "SUSPENDED"
        db.session.commit()
    results, verdict, _ = ev(app, world)
    assert not codes(results)["LICENCE_VALID_AT_TXN"].ok and verdict == "BLOCK"


# Rule 2 — LICENCE_COVERS_SUBSTANCE
def test_rule2_pass(app, world):
    results, _, _ = ev(app, world)
    assert codes(results)["LICENCE_COVERS_SUBSTANCE"].ok


def test_rule2_fail(app, world):
    results, verdict, _ = ev(app, world, sub_id=world["sub2_id"])
    assert not codes(results)["LICENCE_COVERS_SUBSTANCE"].ok and verdict == "BLOCK"


# Rule 3 — COUNTERPARTY_CATEGORY
def test_rule3_pass(app, world):
    results, _, _ = ev(app, world, counterparty_id=world["c2_id"],
                       cp_lic_id=world["lic2_id"])
    assert codes(results)["COUNTERPARTY_CATEGORY"].ok


def test_rule3_fail(app, world):
    results, verdict, _ = ev(app, world, counterparty_id=world["c2_id"])
    assert not codes(results)["COUNTERPARTY_CATEGORY"].ok and verdict == "BLOCK"


# Rule 4 — NO_NEGATIVE_STOCK
def test_rule4_pass(app, world):
    results, _, closing = ev(app, world, qty=50)
    assert codes(results)["NO_NEGATIVE_STOCK"].ok and closing == 50


def test_rule4_fail(app, world):
    results, verdict, closing = ev(app, world, qty=200)
    assert not codes(results)["NO_NEGATIVE_STOCK"].ok and verdict == "BLOCK" and closing < 0


# Rule 5 — QUOTA_80 / 100 / EXCEEDED
def test_rule5_warn_at_80(app, world):
    set_balance(app, world)
    results, verdict, _ = ev(app, world, qty=850)
    r = codes(results)["QUOTA_80"]
    assert r.ok and r.action == "WARN" and verdict == "WARN"


def test_rule5_flag_at_100(app, world):
    set_balance(app, world)
    results, verdict, _ = ev(app, world, qty=1000)
    r = codes(results)["QUOTA_100"]
    assert not r.ok and verdict == "FLAG"


def test_rule5_block_over_100(app, world):
    set_balance(app, world)
    results, verdict, _ = ev(app, world, qty=1100)
    assert not codes(results)["QUOTA_EXCEEDED"].ok and verdict == "BLOCK"


def test_rule5_authority_override_downgrades(app, world):
    set_balance(app, world)
    results, verdict, _ = ev(app, world, qty=1100, override=True)
    assert codes(results)["QUOTA_EXCEEDED"].action == "FLAG" and verdict == "FLAG"


# Rule 6 — POSSESSION_LIMIT_EXCEEDED
def test_rule6_pass(app, world):
    results, _, _ = ev(app, world, qty=100, ttype="ADJUSTMENT")
    assert codes(results)["POSSESSION_LIMIT_EXCEEDED"].ok


def test_rule6_fail(app, world):
    results, verdict, _ = ev(app, world, qty=600, ttype="ADJUSTMENT")
    assert not codes(results)["POSSESSION_LIMIT_EXCEEDED"].ok and verdict == "FLAG"


# Rule 15 — confirmed records cannot be edited
def test_rule15_confirmed_is_immutable(app, world):
    with app.app_context():
        ok, message = rules.can_edit(db.session.get(Transaction, world["seed_txn_id"]))
    assert ok is False and "ADJUSTMENT" in message


def test_rule15_flagged_can_be_edited(app, world):
    with app.app_context():
        txn = db.session.get(Transaction, world["seed_txn_id"])
        txn.status = "FLAGGED"
        db.session.commit()
        ok, _ = rules.can_edit(txn)
    assert ok is True


# Routes
def test_ledger_is_role_scoped(app, client, world):
    with app.app_context():
        other = Transaction(txn_no="OTHER-1", type="SALE", date_time=date.today(),
                            substance_id=world["sub_id"], quantity=1, unit="g",
                            owner_company_id=world["c2_id"], status="CONFIRMED",
                            created_by=world["officer_id"])
        db.session.add(other)
        db.session.commit()
        tid = other.id
    login(client, "alpha@demo.local")
    assert client.get("/ledger/").status_code == 200
    assert client.get(f"/ledger/{tid}").status_code == 403
    assert client.get("/ledger/new").status_code == 200


def test_authority_validation_and_save(app, client, world):
    login_authority(client)
    r = client.post("/ledger/new", data={
        "txn_date": date.today().isoformat(), "substance_id": str(world["sub_id"]),
        "quantity": "50", "txn_type": "SALE", "licence_id": str(world["lic1_id"]),
        "counterparty_id": str(world["c2_id"]),
        "counterparty_licence_id": str(world["lic2_id"]), "action": "validate"},
        follow_redirects=False)
    assert r.status_code == 200 and b"LICENCE_VALID_AT_TXN" in r.data
    r = client.post("/ledger/new", data={
        "txn_date": date.today().isoformat(), "substance_id": str(world["sub_id"]),
        "quantity": "50", "txn_type": "SALE", "licence_id": str(world["lic1_id"]),
        "counterparty_id": str(world["c2_id"]),
        "counterparty_licence_id": str(world["lic2_id"]), "action": "save"},
        follow_redirects=False)
    assert r.status_code == 302
    with app.app_context():
        txn = Transaction.query.filter_by(txn_no=r.location.split("/")[-1]).first() or \
            Transaction.query.order_by(Transaction.id.desc()).first()
        assert txn.status == "CONFIRMED" and txn.hash
        tid = txn.id
    r = client.post(f"/ledger/{tid}/edit", data={"txn_date": date.today().isoformat(),
                    "substance_id": str(world["sub_id"]), "quantity": "10",
                    "txn_type": "SALE", "licence_id": str(world["lic1_id"])},
                    follow_redirects=True)
    assert b"cannot be edited" in r.data
