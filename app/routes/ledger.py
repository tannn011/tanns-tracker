"""Phase 3: transaction entry, stock ledger and rule results (UI)."""
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   url_for)
from flask_login import current_user, login_required
from app.extensions import db
from app.models import Company, Flag, Licence, RuleResult, StockLedger, Substance, Transaction
from app.security import roles_required, visible_company_ids
from app.services import rules, txn_service
from app.services.audit_service import log_event

bp = Blueprint("ledger", __name__, url_prefix="/ledger")


@bp.route("/")
@login_required
def transactions():
    ids = visible_company_ids(current_user)
    q = Transaction.query
    if ids is not None:
        q = q.filter(Transaction.owner_company_id.in_(ids))
    substance, ttype, status = (request.args.get("substance"),
                                request.args.get("type"), request.args.get("status"))
    if substance and substance.isdigit():
        q = q.filter(Transaction.substance_id == int(substance))
    if ttype in rules.INBOUND + rules.OUTBOUND:
        q = q.filter(Transaction.type == ttype)
    if status in ("PENDING", "CONFIRMED", "REJECTED", "FLAGGED"):
        q = q.filter(Transaction.status == status)
    from datetime import datetime
    for key in ("from", "to"):
        raw = request.args.get(key)
        if raw:
            try:
                when = datetime.strptime(raw, "%Y-%m-%d")
                q = q.filter(Transaction.date_time >= when if key == "from"
                             else Transaction.date_time < when)
            except ValueError:
                flash("Date filters must be YYYY-MM-DD.", "warning")
    rows = q.order_by(Transaction.date_time.desc(), Transaction.id.desc()).all()
    return render_template("ledger.html", rows=rows,
                           substances=Substance.query.order_by(Substance.inn_name).all())


def _form_context(txn=None, form=None):
    ids = visible_company_ids(current_user)
    licences = Licence.query
    if ids is not None:
        licences = licences.filter(Licence.company_id.in_(ids))
    return {"txn": txn, "form": form or {},
            "substances": Substance.query.order_by(Substance.inn_name).all(),
            "licences": licences.all(),
            "companies": Company.query.order_by(Company.name).all()}


def _parse(f):
    try:
        return txn_service.parse_form(f, current_user), None
    except PermissionError as exc:
        abort(403)
    except ValueError as exc:
        flash(str(exc), "danger")
        return None, True


@bp.route("/new", methods=["GET", "POST"])
@roles_required("COMPANY", "AUTHORITY")
def new_transaction():
    if request.method == "POST":
        data, failed = _parse(request.form)
        if failed:
            return render_template("transaction_form.html", **_form_context(form=request.form))
        if request.form.get("action") == "validate":
            return render_template("transaction_form.html",
                                   **_form_context(form=request.form), evaluated=data)
        if data["verdict"] == "BLOCK":
            for r in data["results"]:
                if not r.ok and r.action == "BLOCK":
                    flash(r.message, "danger")
            return render_template("transaction_form.html",
                                   **_form_context(form=request.form), evaluated=data)
        try:
            txn = txn_service.record(data, current_user)
        except ValueError as exc:
            flash(str(exc), "danger")
            return render_template("transaction_form.html",
                                   **_form_context(form=request.form), evaluated=data)
        flash(f"Transaction {txn.txn_no} recorded ({txn.status}).", "success")
        return redirect(url_for("ledger.detail", tid=txn.id))
    return render_template("transaction_form.html", **_form_context())


@bp.route("/<int:tid>")
@login_required
def detail(tid):
    txn = db.session.get(Transaction, tid) or abort(404)
    ids = visible_company_ids(current_user)
    if ids is not None and txn.owner_company_id not in ids:
        abort(403)
    results = RuleResult.query.filter_by(txn_id=tid).all()
    flags = Flag.query.filter_by(entity_type="txn", entity_id=tid).all()
    return render_template("transaction_detail.html", txn=txn, results=results, flags=flags)


@bp.route("/stock")
@login_required
def stock():
    ids = visible_company_ids(current_user)
    q = StockLedger.query
    if ids is not None:
        q = q.filter(StockLedger.company_id.in_(ids))
    rows = q.order_by(StockLedger.id.desc()).all()
    return render_template("stock.html", rows=rows)


@bp.route("/<int:tid>/edit", methods=["GET", "POST"])
@roles_required("COMPANY", "AUTHORITY")
def edit(tid):
    txn = db.session.get(Transaction, tid) or abort(404)
    ids = visible_company_ids(current_user)
    if ids is not None and txn.owner_company_id not in ids:
        abort(403)
    ok, message = rules.can_edit(txn)
    if not ok:
        flash(message, "danger")
        return redirect(url_for("ledger.detail", tid=tid))
    if request.method == "POST":
        data, failed = _parse(request.form)
        if failed:
            return render_template("transaction_form.html", **_form_context(txn, request.form))
        if data["verdict"] == "BLOCK":
            for r in data["results"]:
                if not r.ok and r.action == "BLOCK":
                    flash(r.message, "danger")
            return render_template("transaction_form.html",
                                   **_form_context(txn, request.form), evaluated=data)
        old = {"qty": txn.quantity, "type": txn.type}
        txn.type = data["type"]
        txn.date_time = data["when"]
        txn.substance_id = data["substance"].id
        txn.quantity = data["quantity"]
        txn.unit = data["substance"].unit
        txn.licence_used_id = data["licence"].id
        log_event("TXN_EDITED", "txn", txn.id, old, {"qty": txn.quantity})
        db.session.commit()
        flash("Transaction updated.", "success")
        return redirect(url_for("ledger.detail", tid=tid))
    return render_template("transaction_form.html", **_form_context(txn))
