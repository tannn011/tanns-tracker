"""Phase 2 acceptance tests: status engine, register scoping, form, expiry job."""
from datetime import date, datetime, timedelta
from app.extensions import db
from app.models import (AlertFlag, Licence, Notification, Substance, User)
from app.services import status_engine, expiry_job
from tests.conftest import login, login_authority


def test_status_engine_derives_dates(app, world):
    with app.app_context():
        lic = Licence.query.filter_by(licence_no="T-1").first()
        lic.valid_to = date.today() + timedelta(days=200)
        assert status_engine.compute_status(lic) == "ACTIVE"
        lic.valid_to = date.today() + timedelta(days=30)
        assert status_engine.compute_status(lic) == "EXPIRING"
        lic.valid_to = date.today() - timedelta(days=1)
        assert status_engine.compute_status(lic) == "EXPIRED"
        lic.status = "SUSPENDED"
        assert status_engine.compute_status(lic) == "SUSPENDED"   # manual wins


def test_register_is_role_scoped(app, client, world):
    login(client, "alpha@demo.local")
    body = client.get("/licences/").data.decode()
    assert "T-1" in body and "T-2" not in body
    r = client.get(f"/licences/{world['c2'].id}")  # no licence has this id; route is by licence id
    assert r.status_code in (403, 404)
    r = client.get("/licences/new")
    assert r.status_code == 403


def test_authority_can_create_licence_with_substance(app, client, world):
    with app.app_context():
        db.session.add(Substance(inn_name="Phase2 morphine", salt_form="Morphine sulphate",
                                 category="narcotic", unit="g"))
        db.session.commit()
    login_authority(client)
    with app.app_context():
        sub_id = Substance.query.first().id
        company_id = world["c1_id"]
        authority_id = world["auth_id"]
    r = client.post("/licences/new", data={
        "licence_no": "NEW-001", "category": "MANUFACTURE",
        "company_id": str(company_id), "authority_id": str(authority_id),
        "issue_date": "2026-01-01", "valid_from": "2026-01-01", "valid_to": "2027-12-31",
        f"cover_{sub_id}": "1", f"annual_{sub_id}": "500", "remarks": "unit test"},
        follow_redirects=False)
    assert r.status_code == 302
    with app.app_context():
        lic = Licence.query.filter_by(licence_no="NEW-001").first()
        assert lic and lic.covered[0].annual_limit == 500


def test_suspend_requires_reason_and_is_audited(app, client, world):
    login_authority(client)
    with app.app_context():
        lid = Licence.query.filter_by(licence_no="T-1").first().id
    r = client.post(f"/licences/{lid}/status", data={"status": "SUSPENDED", "remarks": ""},
                    follow_redirects=True)
    assert b"reason is mandatory" in r.data.lower()
    with app.app_context():
        assert Licence.query.get(lid).status != "SUSPENDED"
    r = client.post(f"/licences/{lid}/status",
                    data={"status": "SUSPENDED", "remarks": "test inspection",
                          "signature_meaning": "Suspend for inspection",
                          "signature_password": "Demo@1234"},
                    follow_redirects=True)
    assert b"now SUSPENDED" in r.data
    with app.app_context():
        assert Licence.query.get(lid).status == "SUSPENDED"


def test_expiry_job_alerts_once_and_escalates(app, world):
    with app.app_context():
        lic = Licence.query.filter_by(licence_no="T-1").first()
        lic.valid_to = date.today() + timedelta(days=7)
        db.session.commit()
        first = expiry_job.run(today=date.today())
        assert first["expiry_alerts"] >= 1
        assert AlertFlag.query.filter_by(scope_id=lic.id, threshold_key="T7").first()
        count = Notification.query.count()
        second = expiry_job.run(today=date.today())
        assert second["expiry_alerts"] == 0
        assert Notification.query.count() == count

        n = Notification.query.filter_by(template_code="EXPIRY_T7").first()
        n.created_at = datetime.utcnow() - timedelta(hours=74)
        db.session.commit()
        result = expiry_job.run(today=date.today())
        assert result["escalations"] >= 1
        assert Notification.query.filter_by(template_code="ESCALATION").first()


def test_manual_job_is_authority_only(app, client, world):
    login(client, "alpha@demo.local")
    assert client.post("/licences/run-job").status_code == 403
    client.post("/logout")
    login_authority(client)
    r = client.post("/licences/run-job", follow_redirects=True)
    assert b"Daily check" in r.data
