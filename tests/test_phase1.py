"""Phase 1 acceptance tests: auth, TOTP, RBAC scope, lockout, audit chain."""
from datetime import date
import pyotp
from app.extensions import db
from app.models import AuditLog
from app.security import hash_password, verify_password, visible_company_ids
from app.services.audit_service import log_event, verify_chain
from tests.conftest import login, TOTP_SECRET


def test_app_boots_and_protects_dashboard(client):
    r = client.get("/dashboard")
    assert r.status_code == 302 and "/login" in r.headers["Location"]


def test_bcrypt_password_helpers():
    hashed = hash_password("secret")
    assert hashed.startswith("$2b$")
    assert verify_password("secret", hashed) is True
    assert verify_password("wrong", hashed) is False


def test_authority_must_complete_totp(client, world):
    r = login(client, "officer@demo.local")
    assert r.status_code == 302 and "/totp/setup" in r.headers["Location"]
    setup = client.get("/totp/setup")
    assert setup.status_code == 200 and TOTP_SECRET.encode() in setup.data
    code = pyotp.TOTP(TOTP_SECRET).now()
    r = client.post("/totp/setup", data={"code": code}, follow_redirects=False)
    assert r.status_code == 302 and "/dashboard" in r.headers["Location"]
    assert b"Dashboard" in client.get("/dashboard").data


def test_authority_second_login_uses_verify(client, world):
    login(client, "officer@demo.local")
    client.post("/totp/setup", data={"code": pyotp.TOTP(TOTP_SECRET).now()})
    client.post("/logout")
    r = login(client, "officer@demo.local")
    assert r.status_code == 302 and "/totp/verify" in r.headers["Location"]
    r = client.post("/totp/verify", data={"code": pyotp.TOTP(TOTP_SECRET).now()},
                    follow_redirects=False)
    assert r.status_code == 302


def test_company_login_without_totp(client, world):
    r = login(client, "alpha@demo.local")
    assert r.status_code == 302 and "/dashboard" in r.headers["Location"]
    assert b"COMPANY" in client.get("/dashboard").data


def test_lockout_after_five_failures(client, world):
    for _ in range(5):
        login(client, "alpha@demo.local", "wrong")
    r = login(client, "alpha@demo.local")
    assert b"locked" in r.data.lower()


def test_role_scoped_visibility(app, client, world):
    from app.models import User
    with app.app_context():
        officer = db.session.get(User, world["officer_id"])
        company_user = db.session.get(User, world["company_user_id"])
        assert visible_company_ids(officer) is None
        assert visible_company_ids(company_user) == [world["c1_id"]]
    login(client, "alpha@demo.local")
    body = client.get("/dashboard").data
    assert b"E-mail" not in body
    assert b"company01" not in body


def test_company_cannot_see_other_company_count(client, world):
    login(client, "alpha@demo.local")
    body = client.get("/dashboard").data.decode()
    # The dashboard reports only one visible company for a COMPANY user.
    assert "Companies visible <strong class=\"ms-1\">1</strong>" in body


def test_auditor_is_read_only(client, world):
    login(client, "aud@demo.local")
    r = client.post("/dashboard", follow_redirects=True)
    assert b"read-only" in r.data.lower()


def test_audit_chain_and_tamper_detection(app, world):
    with app.app_context():
        log_event("TEST_OK", "test", 1, None, {"v": 1}, commit=True)
        ok, count, problems = verify_chain()
        assert ok and count >= 1 and problems == []
        row = AuditLog.query.order_by(AuditLog.id.desc()).first()
        row.after_json = '{"v": 999}'
        db.session.commit()
        ok, _, problems = verify_chain()
        assert not ok and any("hash mismatch" in p for p in problems)
