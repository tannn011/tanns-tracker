"""Phase 6 tests: audit verification, e-signatures, signed reports and public verify."""
import csv
import io
from app.extensions import db
from app.models import AuditLog, Licence, ReportExport, Renewal, User
from app.services import report_service
from tests.conftest import login, login_authority


def test_audit_route_is_staff_only_and_verifies(app, client, world):
    login(client, "alpha@demo.local")
    assert client.get("/audit").status_code == 403
    client.post("/logout")
    login_authority(client)
    r = client.post("/audit/verify", follow_redirects=True)
    assert b"Chain intact" in r.data
    with app.app_context():
        row = AuditLog.query.order_by(AuditLog.id.desc()).first()
        row.after_json = '{"tampered": true}'
        db.session.commit()
    r = client.post("/audit/verify", follow_redirects=True)
    assert b"CHAIN BROKEN" in r.data


def test_signature_required_for_suspension(app, client, world):
    login_authority(client)
    with app.app_context():
        lid = Licence.query.filter_by(licence_no="T-1").first().id
    base = {"status": "SUSPENDED", "remarks": "inspection finding",
            "signature_meaning": "Suspend licence T-1"}
    r = client.post(f"/licences/{lid}/status", data={**base, "signature_password": "wrong"},
                    follow_redirects=True)
    assert b"electronic signature failed" in r.data.lower()
    with app.app_context():
        assert db.session.get(Licence, lid).status != "SUSPENDED"
    r = client.post(f"/licences/{lid}/status",
                    data={**base, "signature_password": "Demo@1234"}, follow_redirects=True)
    assert b"now SUSPENDED" in r.data
    with app.app_context():
        assert db.session.get(Licence, lid).status == "SUSPENDED"
        assert AuditLog.query.filter_by(action="E_SIGNATURE").first()


def test_signature_required_for_renewal_approval(app, client, world):
    with app.app_context():
        from datetime import date, timedelta
        row = Renewal(licence_id=world["lic1_id"], stage="SCRUTINY",
                      requested_validity=date.today() + timedelta(days=400))
        db.session.add(row)
        db.session.commit()
        rid = row.id
    login_authority(client)
    data = {"stage": "APPROVED", "signature_meaning": "Approved renewal"}
    r = client.post(f"/renewals/{rid}", data={**data, "signature_password": "bad"},
                    follow_redirects=True)
    assert b"electronic signature failed" in r.data.lower()
    r = client.post(f"/renewals/{rid}", data={**data, "signature_password": "Demo@1234"},
                    follow_redirects=True)
    assert b"Renewal marked APPROVED" in r.data
    with app.app_context():
        assert db.session.get(Renewal, rid).stage == "APPROVED"


def test_csv_matches_database_and_is_scoped(app, client, world):
    login(client, "alpha@demo.local")
    r = client.get("/reports/licences.csv")
    assert r.status_code == 200 and r.mimetype.startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.data.decode("utf-8-sig"))))
    assert rows[0][0] == "Licence No"
    assert len(rows) == 2 and rows[1][0] == "T-1"      # company sees only its own licence
    with app.app_context():
        assert AuditLog.query.filter_by(action="REPORT_EXPORTED").first()


def test_signed_pdf_and_public_verify(app, client, world):
    login_authority(client)
    r = client.get("/reports/licences.pdf")
    assert r.status_code == 200 and r.data.startswith(b"%PDF")
    with app.app_context():
        row = ReportExport.query.order_by(ReportExport.id.desc()).first()
        headers, data = report_service.build("licences", db.session.get(User, row.user_id))
        assert row.sha256 == report_service.content_digest("licences", headers, data)
        rid, digest = row.id, row.sha256
    client.post("/logout")
    r = client.get(f"/verify/{rid}")
    assert r.status_code == 200 and digest.encode() in r.data
    assert b"T-1" not in r.data                             # no report data exposed
    r = client.get(f"/verify/{rid}?hash={digest}")
    assert b"matches the stored digest" in r.data
    r = client.get(f"/verify/{rid}?hash=deadbeef")
    assert b"does" in r.data and b"not" in r.data
