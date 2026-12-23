"""Phase 7 tests: risk score/bands, dashboard charts and role-scoped global search."""
from datetime import date, datetime, timedelta
from app.extensions import db
from app.models import (Batch, Company, Flag, Inspection, Licence, Quota,
                        Transaction, User)
from app.services import risk_service
from tests.conftest import login, login_authority


def test_risk_low_by_default(app, world):
    with app.app_context():
        company = db.session.get(Company, world["c1_id"])
        result = risk_service.score(company)
    assert result["score"] == 0 and result["band"] == "LOW" and result["breakdown"] == []


def test_risk_high_with_explainable_breakdown(app, world):
    with app.app_context():
        # 4 HIGH open flags on a transaction owned by c1 (4 x 10 = 40, capped at 40)
        for i in range(4):
            db.session.add(Flag(code="WASTAGE_HIGH", severity="HIGH", entity_type="txn",
                                entity_id=world["seed_txn_id"], reason="test", status="OPEN",
                                raised_by="SYSTEM"))
        # An inspection variance flag (+9) and a reciprocity mismatch (+8)
        insp = Inspection(auditor_id=User.query.filter_by(role="AUDITOR").first().id,
                          company_id=world["c1_id"], date=date.today(), findings="test")
        db.session.add(insp)
        db.session.flush()
        db.session.add(Flag(code="STOCK_VARIANCE", severity="HIGH", entity_type="inspection",
                            entity_id=insp.id, reason="variance", status="OPEN"))
        db.session.add(Flag(code="RECIPROCITY_MISMATCH", severity="MEDIUM", entity_type="txn",
                            entity_id=world["seed_txn_id"], reason="mismatch", status="OPEN"))
        # Quota utilisation 90% (+10)
        quota = Quota.query.filter_by(company_id=world["c1_id"],
                                      substance_id=world["sub_id"]).first()
        quota.allotted_qty = 100
        db.session.add(Transaction(txn_no="RISK-SALE", type="SALE",
                                   date_time=datetime.utcnow(), substance_id=world["sub_id"],
                                   quantity=90, unit="g", owner_company_id=world["c1_id"],
                                   status="CONFIRMED", created_by=world["officer_id"]))
        db.session.commit()
        result = risk_service.score(db.session.get(Company, world["c1_id"]))
    assert result["score"] >= 67 and result["band"] == "HIGH"
    factors = {item["factor"] for item in result["breakdown"]}
    assert {"Open flags", "Quota usage", "Inspection variance", "Reciprocity"} <= factors


def test_dashboard_charts_and_leaderboard_scope(app, client, world):
    login_authority(client)
    body = client.get("/dashboard").data
    for needle in (b"forecastChart", b"quotaChart", b"chart-skeleton",
                   b"Holder risk leaderboard", b"Why this score"):
        assert needle in body
    client.post("/logout")
    login(client, "alpha@demo.local")
    body = client.get("/dashboard").data
    assert b"Your holder risk score" in body
    assert b"Holder risk leaderboard" not in body


def test_global_search_is_scoped_and_covers_all_entities(app, client, world):
    with app.app_context():
        db.session.add(Batch(batch_no="BATCH-77", substance_id=world["sub_id"],
                             company_id=world["c1_id"], quantity_made=100))
        db.session.commit()
    login(client, "alpha@demo.local")
    r = client.get("/search?q=BATCH-77")
    assert b"BATCH-77" in r.data
    r = client.get("/search?q=T-2")
    assert b"<code>T-2</code>" not in r.data                 # belongs to c2
    client.post("/logout")
    login_authority(client)
    r = client.get("/search?q=T-2")
    assert b"<code>T-2</code>" in r.data
    assert b"Search" in r.data
