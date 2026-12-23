"""Application factory for Tann's Tracker v2."""
import os
from flask import Flask, render_template, request, session
from flask_login import current_user

from app.config import Config, INSTANCE_DIR
from app.extensions import db, migrate, csrf, login_manager, limiter


def create_app(config_object=Config):
    os.makedirs(INSTANCE_DIR, exist_ok=True)
    os.makedirs(Config.UPLOAD_DIR, exist_ok=True)
    app = Flask(__name__, instance_path=str(INSTANCE_DIR))
    app.config.from_object(config_object)

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    login_manager.init_app(app)
    limiter.init_app(app)

    from app.models import User
    from app.services.audit_service import verify_chain

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    from app.routes.auth import bp as auth_bp
    from app.routes.main import bp as main_bp
    from app.routes.licences import bp as licences_bp
    from app.routes.ledger import bp as ledger_bp
    from app.routes.compliance import bp as ops_bp
    from app.routes.renewals import bp as renewals_bp
    from app.routes.comms import bp as comms_bp
    from app.routes.admin import bp as admin_bp
    from app.routes.api import bp as api_bp, swagger_ui as api_docs
    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(licences_bp)
    app.register_blueprint(ledger_bp)
    app.register_blueprint(ops_bp)
    app.register_blueprint(renewals_bp)
    app.register_blueprint(comms_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp)
    app.add_url_rule("/api/docs", "api_docs", api_docs)

    from app.cli import register as register_cli
    register_cli(app)

    @app.before_request
    def _guard():
        session.permanent = True
        if current_user.is_authenticated and current_user.role == "AUDITOR" \
                and request.method in ("POST", "PUT", "PATCH", "DELETE") \
                and request.endpoint not in ("auth.logout", "ops.new_inspection"):
            from flask import flash, redirect, url_for
            flash("Auditor accounts are read-only.", "warning")
            return redirect(request.referrer or url_for("main.dashboard"))

    @app.context_processor
    def _globals():
        return {"APP_NAME": app.config["APP_NAME"], "VERSION": app.config["VERSION"],
                "PRINCIPAL": app.config["PRINCIPAL_INVESTIGATOR"],
                "BANNER": app.config["BANNER"],
                "NOTIFY_MODE": app.config["NOTIFY_MODE"],
                "MAX_UPLOAD_MB": app.config["MAX_UPLOAD_MB"],
                "today": __import__("datetime").date.today()}

    @app.errorhandler(403)
    def _403(_e):
        if request.path.startswith("/api/"):
            from flask import jsonify
            return jsonify({"error": "FORBIDDEN"}), 403
        return render_template("error.html", code=403, msg="You do not have permission."), 403

    @app.errorhandler(404)
    def _404(_e):
        if request.path.startswith("/api/"):
            from flask import jsonify
            return jsonify({"error": "NOT_FOUND"}), 404
        return render_template("error.html", code=404, msg="Page not found."), 404

    @app.errorhandler(500)
    def _500(_e):
        db.session.rollback()
        app.logger.exception("Unhandled error")
        if request.path.startswith("/api/"):
            from flask import jsonify
            return jsonify({"error": "INTERNAL_ERROR"}), 500
        return render_template("error.html", code=500, msg="Internal error - logged."), 500

    from app.jobs.scheduler import start as start_scheduler
    start_scheduler(app)

    return app
