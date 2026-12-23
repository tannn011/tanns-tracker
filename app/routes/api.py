"""Scoped JSON API v1 with API-key authentication and OpenAPI 3.0 spec."""
import hmac
from datetime import date
from flask import (Blueprint, Response, abort, current_app, jsonify, render_template,
                   request, url_for)
from flask_login import current_user, login_user
from app.extensions import csrf, db
from app.models import (Company, Flag, Licence, RuleResult, StockLedger, Substance,
                        Transaction, User)
from app.security import roles_required, visible_company_ids
from app.services import report_service, rules, txn_service

bp = Blueprint("api", __name__, url_prefix="/api/v1")
csrf.exempt(bp)


@bp.before_request
def api_auth():
    if request.endpoint in ("api.health", "api.openapi"):
        return None
    tokens = current_app.config["API_TOKENS"]
    header = request.headers.get("X-API-Key") or ""
    if not header and request.headers.get("Authorization", "").lower().startswith("bearer "):
        header = request.headers["Authorization"][7:].strip()
    matched = next((email for key, email in tokens.items()
                    if hmac.compare_digest(key, header)), None)
    if not matched:
        return jsonify({"error": "UNAUTHORIZED", "message": "Valid X-API-Key required."}), 401
    user = User.query.filter_by(email=matched).first()
    if not user or not user.is_active:
        return jsonify({"error": "UNAUTHORIZED", "message": "Token user inactive."}), 401
    login_user(user, remember=False, force=True)
    return None


@bp.errorhandler(403)
def _403(_e):
    return jsonify({"error": "FORBIDDEN", "message": "Outside your role scope."}), 403


@bp.errorhandler(404)
def _404(_e):
    return jsonify({"error": "NOT_FOUND"}), 404


def _licence_json(l):
    return {"id": l.id, "licence_no": l.licence_no, "holder": l.company.name,
            "category": l.category, "status": l.status,
            "valid_from": str(l.valid_from), "valid_to": str(l.valid_to),
            "substances": [{"name": c.substance.inn_name, "annual_limit": c.annual_limit,
                            "possession_limit": c.possession_limit} for c in l.covered]}


def _txn_json(t):
    return {"id": t.id, "txn_no": t.txn_no, "date_time": str(t.date_time),
            "type": t.type, "substance": t.substance.inn_name,
            "quantity": t.quantity, "unit": t.unit,
            "owner": t.owner.name if t.owner else None,
            "status": t.status, "hash": t.hash}


@bp.route("/health")
def health():
    return jsonify({"status": "ok", "version": current_app.config["VERSION"],
                    "notify_mode": current_app.config["NOTIFY_MODE"],
                    "data": "SYNTHETIC - FOR ACADEMIC DEMONSTRATION"})


@bp.route("/licences")
def licences():
    ids = visible_company_ids(current_user)
    q = Licence.query
    if ids is not None:
        q = q.filter(Licence.company_id.in_(ids))
    if request.args.get("status"):
        q = q.filter(Licence.status == request.args["status"])
    if request.args.get("q"):
        q = q.filter(Licence.licence_no.ilike(f"%{request.args['q']}%"))
    limit = min(int(request.args.get("limit", 50)), 200)
    offset = max(int(request.args.get("offset", 0)), 0)
    rows = q.order_by(Licence.id).limit(limit).offset(offset).all()
    return jsonify({"total": q.count(), "items": [_licence_json(l) for l in rows]})


@bp.route("/licences/<int:lid>")
def licence_detail(lid):
    l = db.session.get(Licence, lid) or abort(404)
    ids = visible_company_ids(current_user)
    if ids is not None and l.company_id not in ids:
        abort(403)
    return jsonify(_licence_json(l))


@bp.route("/transactions")
def transactions():
    ids = visible_company_ids(current_user)
    q = Transaction.query
    if ids is not None:
        q = q.filter(Transaction.owner_company_id.in_(ids))
    if request.args.get("type"):
        q = q.filter(Transaction.type == request.args["type"])
    if request.args.get("status"):
        q = q.filter(Transaction.status == request.args["status"])
    limit = min(int(request.args.get("limit", 50)), 200)
    offset = max(int(request.args.get("offset", 0)), 0)
    rows = q.order_by(Transaction.date_time.desc()).limit(limit).offset(offset).all()
    return jsonify({"total": q.count(), "items": [_txn_json(t) for t in rows]})


@bp.route("/transactions", methods=["POST"])
def create_transaction():
    payload = request.get_json(silent=True) or {}
    try:
        data = txn_service.parse_form(payload, current_user)
    except PermissionError:
        abort(403)
    except ValueError as exc:
        return jsonify({"error": "INVALID_INPUT", "message": str(exc)}), 422
    if data["verdict"] == "BLOCK":
        return jsonify({"error": "RULES_BLOCKED",
                        "results": [r._asdict() for r in data["results"] if not r.ok]}), 422
    txn = txn_service.record(data, current_user)
    return jsonify({"id": txn.id, "txn_no": txn.txn_no, "status": txn.status,
                    "verdict": data["verdict"],
                    "results": [r._asdict() for r in data["results"]]}), 201


@bp.route("/stock")
def stock():
    ids = visible_company_ids(current_user)
    q = StockLedger.query
    if ids is not None:
        q = q.filter(StockLedger.company_id.in_(ids))
    rows = q.order_by(StockLedger.id.desc()).limit(200).all()
    return jsonify({"items": [{"id": r.id, "company": r.company.name,
                               "substance": r.substance.inn_name, "opening": r.opening,
                               "change": r.change, "closing": r.closing} for r in rows]})


@bp.route("/flags")
@roles_required("AUTHORITY", "AUDITOR")
def flags():
    rows = Flag.query.order_by(Flag.id.desc()).limit(200).all()
    return jsonify({"items": [{"id": f.id, "code": f.code, "severity": f.severity,
                               "entity_type": f.entity_type, "entity_id": f.entity_id,
                               "reason": f.reason, "status": f.status} for f in rows]})


@bp.route("/reports/<kind>.<fmt>")
def report(kind, fmt):
    if kind not in {k for k, _, _ in report_service.REPORTS} or fmt not in ("csv", "pdf"):
        return jsonify({"error": "UNKNOWN_REPORT"}), 404
    data, mimetype, filename, rid = report_service.export(kind, fmt, current_user)
    return Response(data, mimetype=mimetype,
                    headers={"Content-Disposition": f"attachment; filename={filename}",
                             "X-Report-Id": str(rid)})


@bp.route("/openapi.json")
def openapi():
    return jsonify({
        "openapi": "3.0.3",
        "info": {"title": "Tann's Tracker v2 API", "version": "2.0.0",
                 "description": "Synthetic academic demo. All data is fictional."},
        "servers": [{"url": "/api/v1"}],
        "components": {"securitySchemes": {"ApiKeyAuth": {
            "type": "apiKey", "in": "header", "name": "X-API-Key"}}},
        "security": [{"ApiKeyAuth": []}],
        "paths": {
            "/health": {"get": {"summary": "Health and mode", "security": [], "responses": {"200": {"description": "OK"}}}},
            "/licences": {"get": {"summary": "Scoped licence list (q, status, limit, offset)",
                                  "responses": {"200": {"description": "Licences"}}}},
            "/licences/{lid}": {"get": {"summary": "Licence detail with substance limits",
                "parameters": [{"name": "lid", "in": "path", "required": True, "schema": {"type": "integer"}}],
                "responses": {"200": {"description": "Licence"}, "403": {"description": "Out of scope"}}}},
            "/transactions": {
                "get": {"summary": "Scoped transaction list", "responses": {"200": {"description": "Transactions"}}},
                "post": {"summary": "Validate and record a transaction using rules 1-6 and 15",
                         "requestBody": {"required": True, "content": {"application/json": {
                             "schema": {"type": "object", "properties": {
                                 "txn_date": {"type": "string", "format": "date"},
                                 "substance_id": {"type": "integer"},
                                 "licence_id": {"type": "integer"},
                                 "quantity": {"type": "number"},
                                 "txn_type": {"type": "string"},
                                 "counterparty_id": {"type": "integer"}}}}}},
                         "responses": {"201": {"description": "Recorded with rule results"},
                                       "422": {"description": "Invalid input or blocked by rules"}}}},
            "/stock": {"get": {"summary": "Scoped stock ledger", "responses": {"200": {"description": "Entries"}}}},
            "/flags": {"get": {"summary": "Flag register (Authority/Auditor only)",
                               "responses": {"200": {"description": "Flags"}}}},
            "/reports/{kind}.{fmt}": {"get": {"summary": "Scoped CSV or signed PDF report",
                "parameters": [{"name": "kind", "in": "path", "required": True, "schema": {"type": "string"}},
                               {"name": "fmt", "in": "path", "required": True, "schema": {"type": "string", "enum": ["csv", "pdf"]}}],
                "responses": {"200": {"description": "File download"}}}}
        }})


def swagger_ui():
    return """<!doctype html><html><head><meta charset="utf-8">
<title>Tann's Tracker v2 — API docs</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css">
</head><body><div id="swagger-ui"></div>
<script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
<script>SwaggerUIBundle({url:'/api/v1/openapi.json', dom_id:'#swagger-ui'});</script>
</body></html>"""
