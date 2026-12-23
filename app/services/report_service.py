"""Scoped report builders plus CSV / signed-PDF export with QR verification."""
import csv
import hashlib
import io
import json
from collections import defaultdict
from datetime import date
from flask import current_app, request, url_for
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (Image, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)
import qrcode

from app.config import INSTANCE_DIR
from app.extensions import db
from app.models import (Flag, Licence, Notification, Quota, ReportExport,
                        StockLedger, Substance, Transaction, User)
from app.security import visible_company_ids
from app.services.audit_service import log_event

REPORTS = [
    ("licences", "Licence status report", "Status, holder, category and validity window."),
    ("transactions", "Transaction ledger", "All movements in scope with status and remarks."),
    ("alerts", "Alert log", "Notifications, delivery status and acknowledgement."),
    ("quotas", "Quota utilisation", "Allotment and cumulative use per holder/substance."),
    ("stock", "Stock reconciliation", "Append-only stock ledger entries."),
    ("flags", "Flag register", "Rule failures, severity and resolution state."),
    ("forecast", "Expiry forecast", "Licences expiring per month over the next 12 months."),
    ("incb", "INCB-style annual summary", "Opening, production, receipts, issues and closing stock."),
]


def _scoped(model, company_column, user):
    ids = visible_company_ids(user)
    q = model.query
    if ids is not None:
        q = q.filter(getattr(model, company_column).in_(ids))
    return q.all()


def _quota_used(company_id, substance_id, year):
    rows = Transaction.query.filter(Transaction.owner_company_id == company_id,
                                    Transaction.substance_id == substance_id).all()
    return sum(t.quantity for t in rows
               if t.date_time.year == year and t.type in ("SALE", "EXPORT", "WASTAGE", "DESTRUCTION"))


def build(kind, user):
    if kind == "licences":
        headers = ["Licence No", "Holder", "Category", "Status", "Valid From", "Valid To"]
        rows = [[l.licence_no, l.company.name, l.category, l.status,
                 str(l.valid_from), str(l.valid_to)] for l in _scoped(Licence, "company_id", user)]
    elif kind == "transactions":
        headers = ["Txn No", "Date", "Owner", "Substance", "Type", "Qty", "Status"]
        rows = [[t.txn_no, str(t.date_time), t.owner.name if t.owner else "-",
                 t.substance.inn_name, t.type, t.quantity, t.status]
                for t in _scoped(Transaction, "owner_company_id", user)]
    elif kind == "alerts":
        ids = visible_company_ids(user)
        q = Notification.query
        if ids is not None:
            user_ids = [u.id for u in User.query.filter(User.company_id.in_(ids)).all()]
            q = q.filter(Notification.user_id.in_(user_ids))
        headers = ["ID", "Created", "Template", "Channel", "Status", "Acknowledged"]
        rows = [[n.id, str(n.created_at), n.template_code, n.channel, n.status,
                 str(n.acknowledged_at or "-")] for n in q.order_by(Notification.created_at.desc()).all()]
    elif kind == "quotas":
        headers = ["Holder", "Substance", "Year", "Allotted", "Used", "%"]
        rows = []
        for q in _scoped(Quota, "company_id", user):
            used = _quota_used(q.company_id, q.substance_id, q.period_year)
            rows.append([q.company.name, q.substance.inn_name, q.period_year,
                         q.allotted_qty, used, round(used / q.allotted_qty * 100, 1)])
    elif kind == "stock":
        headers = ["ID", "Company", "Substance", "Opening", "Change", "Closing"]
        rows = [[r.id, r.company.name, r.substance.inn_name, r.opening, r.change, r.closing]
                for r in _scoped(StockLedger, "company_id", user)]
    elif kind == "flags":
        headers = ["ID", "Code", "Severity", "Entity", "Status", "Reason"]
        rows = [[f.id, f.code, f.severity, f"{f.entity_type}#{f.entity_id}",
                 f.status, (f.reason or "")[:120]] for f in Flag.query.order_by(Flag.id.desc()).all()
                if visible_company_ids(user) is None]
    elif kind == "forecast":
        headers = ["Month", "Expiring licences"]
        today = date.today()
        counts = defaultdict(int)
        for l in _scoped(Licence, "company_id", user):
            delta = (l.valid_to - today).days
            if 0 <= delta <= 365:
                month = (today.year + (today.month - 1 + delta // 30) // 12,
                         (today.month - 1 + delta // 30) % 12 + 1)
                counts[f"{month[0]}-{month[1]:02d}"] += 1
        rows = [[k, counts[k]] for k in sorted(counts)]
    elif kind == "incb":
        headers = ["Substance", "Unit", "Opening", "Production", "Receipts", "Issues", "Closing"]
        year = date.today().year
        rows = []
        for sub in Substance.query.all():
            txns = [t for t in _scoped(Transaction, "owner_company_id", user)
                    if t.substance_id == sub.id and t.date_time.year == year]
            prod = sum(t.quantity for t in txns if t.type == "MANUFACTURE")
            rec = sum(t.quantity for t in txns if t.type in ("PURCHASE", "IMPORT"))
            iss = sum(t.quantity for t in txns if t.type in ("SALE", "EXPORT"))
            led = [r.closing for r in StockLedger.query.filter_by(substance_id=sub.id).all()]
            closing = led[-1] if led else 0
            rows.append([sub.inn_name, sub.unit, 0, prod, rec, iss, closing])
    else:
        raise KeyError(kind)
    return headers, rows


def content_digest(kind, headers, rows):
    payload = json.dumps({"report": kind, "headers": headers, "rows": rows},
                         sort_keys=True, default=str).encode()
    return hashlib.sha256(payload).hexdigest()


def export(kind, fmt, user):
    headers, rows = build(kind, user)
    digest = content_digest(kind, headers, rows)
    record = ReportExport(user_id=user.id, report_type=kind, format=fmt,
                          filters_json=json.dumps(request.args), sha256=digest)
    db.session.add(record)
    db.session.flush()
    verify_url = request.host_url.rstrip("/") + url_for("admin.verify_report", rid=record.id)
    if fmt == "csv":
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(headers)
        writer.writerows(rows)
        data, mimetype = out.getvalue().encode("utf-8-sig"), "text/csv"
    else:
        data = _pdf(kind, headers, rows, digest, verify_url)
        mimetype = "application/pdf"
    log_event("REPORT_EXPORTED", "report", record.id, None,
              {"type": kind, "format": fmt, "rows": len(rows), "sha256": digest})
    db.session.commit()
    stamp = date.today().strftime("%Y%m%d")
    return data, mimetype, f"{kind}_{stamp}.{fmt}", record.id


def _pdf(kind, headers, rows, digest, verify_url):
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4),
                            title=f"Tann's Tracker v2 - {kind}",
                            leftMargin=30, rightMargin=30, topMargin=30, bottomMargin=30)
    styles = getSampleStyleSheet()
    story = [Paragraph(f"Tann's Tracker v2 — {kind.replace('_', ' ').title()}",
                       styles["Heading2"]),
             Paragraph("Synthetic academic demo data — not an official regulatory record",
                       styles["Normal"]), Spacer(1, 10)]
    table_data = [headers] + [[str(c) for c in row] for row in rows[:500]]
    table = Table(table_data, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1d4ed8")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#dbe3ef")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(table)
    story.append(Spacer(1, 14))
    qr = qrcode.make(verify_url)
    qr_path = INSTANCE_DIR / "_qr_verify.png"
    qr.save(str(qr_path), format="PNG")
    footer = Table([[Image(str(qr_path), width=64, height=64),
                     Paragraph(f"<b>Content SHA-256:</b> {digest}<br/>"
                               f"<b>Verify at:</b> {verify_url}<br/>"
                               f"<b>Exported:</b> {date.today().isoformat()}", styles["Normal"])]],
                   hAlign="LEFT")
    footer.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story.append(footer)
    doc.build(story)
    return buf.getvalue()
