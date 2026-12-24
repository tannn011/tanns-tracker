"""Sign-in with bcrypt passwords, lockout and mandatory Authority TOTP."""
import time
from datetime import datetime, timedelta
from flask import (Blueprint, current_app, flash, redirect, render_template,
                   request, session, url_for)
from flask_login import current_user, login_user, logout_user
from sqlalchemy import func
from app.extensions import db, limiter
from app.models import User
from app.security import (hash_password, new_totp_secret, totp_uri, verify_password,
                          verify_totp, record_login)

bp = Blueprint("auth", __name__)
PENDING_KEY, PENDING_TS = "pending_user", "pending_ts"


def _pending():
    uid = session.get(PENDING_KEY)
    if not uid or time.time() - session.get(PENDING_TS, 0) > 600:
        return None
    return db.session.get(User, uid)


def _begin_2fa(user):
    if not user.totp_secret:
        user.totp_secret = new_totp_secret()
    session[PENDING_KEY], session[PENDING_TS] = user.id, time.time()
    db.session.commit()


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute")
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        user = User.query.filter(func.lower(User.email) == email).first()

        if user and user.is_locked:
            flash("Account temporarily locked. Try again later.", "danger")
            record_login("LOGIN_BLOCKED_LOCKED", user, request.remote_addr)
            return render_template("login.html")
        if user and user.is_active and verify_password(password, user.password_hash):
            user.failed_logins, user.locked_until = 0, None
            if user.role == "AUTHORITY" and current_app.config["TOTP_ENFORCED"]:
                _begin_2fa(user)
                record_login("LOGIN_PASSWORD_OK", user, request.remote_addr)
                return redirect(url_for("auth.verify_otp" if user.totp_confirmed
                                        else "auth.setup_totp"))
            login_user(user)
            record_login("LOGIN_SUCCESS", user, request.remote_addr)
            db.session.commit()
            return redirect(url_for("main.dashboard"))

        if user:
            user.failed_logins += 1
            if user.failed_logins >= current_app.config["MAX_FAILED_LOGINS"]:
                user.locked_until = datetime.utcnow() + timedelta(
                    minutes=current_app.config["LOCKOUT_MINUTES"])
                user.failed_logins = 0
                flash("Too many failed attempts - account locked.", "danger")
            record_login("LOGIN_FAILED", user, request.remote_addr)
        else:
            record_login("LOGIN_FAILED_UNKNOWN", None, request.remote_addr)
        db.session.commit()
        flash("Invalid e-mail or password.", "danger")
    return render_template("login.html")


@bp.route("/totp/setup", methods=["GET", "POST"])
def setup_totp():
    user = _pending()
    if not user or user.role != "AUTHORITY":
        return redirect(url_for("auth.login"))
    if user.totp_confirmed:
        return redirect(url_for("auth.verify_otp"))
    if request.method == "POST":
        if verify_totp(user.totp_secret, request.form.get("code")):
            user.totp_confirmed = True
            session.pop(PENDING_KEY, None)
            session.pop(PENDING_TS, None)
            login_user(user)
            record_login("LOGIN_TOTP_SETUP", user, request.remote_addr)
            db.session.commit()
            return redirect(url_for("main.dashboard"))
        flash("That code did not match. Try again.", "danger")
    return render_template("setup_totp.html", secret=user.totp_secret,
                           uri=totp_uri(user, user.totp_secret))


@bp.route("/totp/verify", methods=["GET", "POST"])
def verify_otp():
    user = _pending()
    if not user or user.role != "AUTHORITY":
        return redirect(url_for("auth.login"))
    if request.method == "POST":
        if verify_totp(user.totp_secret, request.form.get("code")):
            session.pop(PENDING_KEY, None)
            session.pop(PENDING_TS, None)
            login_user(user)
            record_login("LOGIN_TOTP_OK", user, request.remote_addr)
            db.session.commit()
            return redirect(url_for("main.dashboard"))
        flash("Invalid or expired code.", "danger")
    return render_template("verify_otp.html")


@bp.route("/logout", methods=["POST"])
def logout():
    if current_user.is_authenticated:
        record_login("LOGOUT", current_user, request.remote_addr)
        db.session.commit()
        logout_user()
    flash("Signed out.", "info")
    return redirect(url_for("auth.login"))
