"""Phase 5 tests: templates, transports, retries, escalation and renewal workflow."""
import io
from datetime import date, datetime, timedelta
from app.extensions import db
from app.models import Licence, Notification, Outbox, Renewal, Settings, User
from app.services import notification_service as notify, settings_service
from tests.conftest import login, login_authority


def test_template_render(app):
    with app.app_context():
        body = settings_service.render("EXPIRY", holder="Alpha", licence_no="L-1",
                                       expiry_date="01-Jan-2027", days_left=30)
    assert "Alpha" in body and "L-1" in body and "30" in body


def test_mock_delivery_outbox_and_wa_link(app, world):
    with app.app_context():
        user = db.session.get(User, world["company_user_id"])
        rows = notify.notify_users([user], "EXPIRY", holder="Alpha", licence_no="L-1",
                                   expiry_date="01-Jan-2027", days_left=30)
        channels = {r.channel: r.status for r in rows}
        assert channels["IN_APP"] == "DELIVERED"
        assert channels["EMAIL"] == "DELIVERED"
        assert channels["WHATSAPP"] == "DELIVERED"
        assert Outbox.query.filter_by(channel="EMAIL", status="MOCK-STORED").first()
        assert notify.wa_link("+91 98765 43210", "Hello") == \
            "https://wa.me/919876543210?text=Hello"


def test_retry_with_backoff(app, world):
    with app.app_context():
        n = Notification(user_id=world["company_user_id"], channel="EMAIL",
                         template_code="EXPIRY", body="Test retry", status="FAILED",
                         attempts=1, created_at=datetime.utcnow() - timedelta(minutes=30))
        fresh = Notification(user_id=world["company_user_id"], channel="EMAIL",
                             template_code="EXPIRY", body="Fresh", status="FAILED",
                             attempts=1, created_at=datetime.utcnow())
        db.session.add_all([n, fresh])
        db.session.commit()
        old_id, fresh_id = n.id, fresh.id
        assert notify.retry_failed() == 1
        assert db.session.get(Notification, old_id).status == "DELIVERED"
        assert db.session.get(Notification, fresh_id).status == "FAILED"


def test_escalation_creates_authority_notice(app, world):
    with app.app_context():
        n = Notification(user_id=world["company_user_id"], channel="IN_APP",
                         template_code="EXPIRY", body="Unacknowledged", status="DELIVERED")
        db.session.add(n)
        db.session.commit()
        notify.escalate(n, holder="Alpha Synthetic", licence_no="T-1")
        assert n.escalation_level == 1
        assert Notification.query.filter_by(template_code="ESCALATION").first()


def test_renewal_workflow_and_rbac(app, client, world):
    login(client, "alpha@demo.local")
    requested = (date.today() + timedelta(days=400)).isoformat()
    r = client.post("/renewals/new", data={"licence_id": str(world["lic1_id"]),
                    "requested_validity": requested, "remarks": "renew"},
                    follow_redirects=False)
    assert r.status_code == 302
    with app.app_context():
        row = Renewal.query.first()
        rid = row.stage
        assert rid == "SUBMITTED" and row.requested_validity.isoformat() == requested
        assert db.session.get(Licence, world["lic1_id"]).status == "RENEWAL_PENDING"
        assert Notification.query.filter_by(template_code="RENEWAL_SUBMITTED").first()
        renewal_id = row.id
    # Company cannot approve
    assert client.post(f"/renewals/{renewal_id}",
                       data={"stage": "APPROVED"}).status_code == 403
    client.post("/logout")
    login_authority(client)
    client.post(f"/renewals/{renewal_id}", data={"stage": "SCRUTINY", "note": ""})
    client.post(f"/renewals/{renewal_id}", data={"stage": "QUERY_RAISED",
                                                 "note": "Submit returns"})
    with app.app_context():
        assert db.session.get(Renewal, renewal_id).stage == "QUERY_RAISED"
        assert Notification.query.filter_by(template_code="RENEWAL_QUERY").first()
    client.post("/logout")
    login(client, "alpha@demo.local")
    client.post(f"/renewals/{renewal_id}", data={"stage": "QUERY_REPLIED",
                                                 "note": "Enclosed"})
    client.post("/logout")
    login_authority(client)
    r = client.post(f"/renewals/{renewal_id}", data={"stage": "APPROVED", "note": "OK",
                    "signature_meaning": "Approved renewal",
                    "signature_password": "Demo@1234"}, follow_redirects=True)
    assert b"Renewal marked APPROVED" in r.data
    with app.app_context():
        assert db.session.get(Licence, world["lic1_id"]).valid_to.isoformat() == requested
        assert Notification.query.filter_by(template_code="RENEWAL_APPROVED").first()


def test_renewal_rejects_non_pdf(app, client, world):
    login(client, "alpha@demo.local")
    r = client.post("/renewals/new", data={
        "licence_id": str(world["lic1_id"]),
        "requested_validity": (date.today() + timedelta(days=400)).isoformat(),
        "attachment": (io.BytesIO(b"hello"), "notes.txt")}, follow_redirects=True)
    assert b"Only PDF attachments" in r.data
    with app.app_context():
        assert Renewal.query.count() == 0


def test_whatsapp_desk_and_templates(app, client, world):
    with app.app_context():
        notify.notify_company(world["c1_id"], "EXPIRY", holder="Alpha",
                              licence_no="T-1", expiry_date="01-Jan-2027", days_left=30)
        nid = Notification.query.filter_by(channel="IN_APP").first().id
    login_authority(client)
    body = client.get("/messages/whatsapp").data
    assert b"wa.me/919876543210" in body
    r = client.post("/messages/whatsapp/mark-sent", data={"nid": str(nid)},
                    follow_redirects=True)
    assert b"Marked as sent" in r.data
    with app.app_context():
        o = Outbox.query.filter_by(notification_id=nid, channel="WhatsApp").first()
        assert o and o.status == "MANUAL-SENT"
    r = client.post("/messages/templates", data={
        "RENEWAL_APPROVED": "Custom approved {licence_no}"}, follow_redirects=True)
    assert b"Templates saved" in r.data
    with app.app_context():
        assert db.session.get(Settings, "RENEWAL_APPROVED").value == \
            "Custom approved {licence_no}"
