"""JSON API v1 tests: auth, role scoping, shared rules, reports and OpenAPI."""
import json
from app.extensions import db
from app.models import AuditLog, RuleResult, StockLedger, Transaction

AUTH = {"X-API-Key": "test-authority-key"}
COMPANY = {"X-API-Key": "test-company-key"}


def test_health_and_openapi(app, client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and "SYNTHETIC" in r.get_json()["data"]
    spec = client.get("/api/v1/openapi.json").get_json()
    assert spec["openapi"].startswith("3.0") and "/transactions" in spec["paths"]
    assert client.get("/api/docs").status_code == 200


def test_api_key_required(app, client, world):
    assert client.get("/api/v1/licences").status_code == 401
    assert client.get("/api/v1/licences", headers={"X-API-Key": "bad"}).status_code == 401
    r = client.get("/api/v1/licences", headers={"Authorization": "Bearer test-authority-key"})
    assert r.status_code == 200 and len(r.get_json()["items"]) == 2


def test_api_role_scoping(app, client, world):
    r = client.get("/api/v1/licences", headers=COMPANY)
    assert r.status_code == 200 and [i["licence_no"] for i in r.get_json()["items"]] == ["T-1"]
    assert client.get(f"/api/v1/licences/{world['lic2_id']}", headers=COMPANY).status_code == 403
    assert client.get("/api/v1/flags", headers=COMPANY).status_code == 403
    assert client.get("/api/v1/flags", headers=AUTH).status_code == 200


def test_api_post_transaction_uses_shared_rules(app, client, world):
    payload = {"txn_date": "2026-12-22", "substance_id": world["sub_id"],
               "licence_id": world["lic1_id"], "quantity": "10", "txn_type": "SALE"}
    r = client.post("/api/v1/transactions", json=payload, headers=COMPANY)
    assert r.status_code == 201 and r.get_json()["status"] == "CONFIRMED"
    tid = r.get_json()["id"]
    with app.app_context():
        assert RuleResult.query.filter_by(txn_id=tid).count() >= 4
        assert StockLedger.query.filter_by(txn_id=tid).first().closing == 90

    bad = {**payload, "quantity": "200"}
    r = client.post("/api/v1/transactions", json=bad, headers=COMPANY)
    assert r.status_code == 422 and r.get_json()["error"] == "RULES_BLOCKED"
    assert "NO_NEGATIVE_STOCK" in [x["code"] for x in r.get_json()["results"]]


def test_api_report_export(app, client, world):
    r = client.get("/api/v1/reports/licences.csv", headers=AUTH)
    assert r.status_code == 200 and b"Licence No" in r.data
    assert r.headers.get("X-Report-Id")
    with app.app_context():
        assert AuditLog.query.filter_by(action="REPORT_EXPORTED").first()
