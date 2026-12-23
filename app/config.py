"""Environment-driven configuration for Tann's Tracker v2 (Phase 1)."""
import json
import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
INSTANCE_DIR = BASE_DIR / "instance"


class Config:
    APP_NAME = "Tann's Tracker v2"
    VERSION = "2.0.0-phase1"
    PRINCIPAL_INVESTIGATOR = "Tanush Kadam"
    BANNER = "Synthetic demo data - for academic demonstration only"

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
    uri = os.getenv("DATABASE_URL") or "sqlite:///" + str(INSTANCE_DIR / "tanns_v2.db")
    if uri.startswith("postgres://"):            # Render supplies postgres://; SQLAlchemy 2 needs postgresql://
        uri = "postgresql://" + uri[len("postgres://"):]
    SQLALCHEMY_DATABASE_URI = uri
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    WTF_CSRF_ENABLED = True
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=15)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # mock | sandbox | live  (Phase 5 wires the transports)
    NOTIFY_MODE = os.getenv("NOTIFY_MODE", "mock").strip().lower()
    TOTP_ENFORCED = os.getenv("TOTP_ENFORCED", "true").strip().lower() in ("1", "true", "yes")
    SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "").strip()
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").strip().lower() in ("1", "true", "yes")
    MAIL_FROM = os.getenv("MAIL_FROM", "tanns-tracker@demo.local")
    TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
    TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    TWILIO_FROM = os.getenv("TWILIO_FROM", "").strip()
    NOTIFY_MAX_ATTEMPTS = 3
    NOTIFY_BACKOFF_MINUTES = 5
    UPLOAD_DIR = INSTANCE_DIR / "uploads"
    MAX_UPLOAD_MB = 5
    # API key -> user email. Replace demo keys before any real deployment.
    API_TOKENS = json.loads(os.getenv("API_TOKENS") or json.dumps({
        "demo-authority-key": "kadamtanush99@gmail.com",
        "demo-company-key": "company01@demo.local",
    }))

    RATELIMIT_ENABLED = True
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_DEFAULT = "10 per minute"
    SCHEDULER_ENABLED = os.getenv("SCHEDULER_ENABLED", "true").strip().lower() in ("1", "true", "yes")
    DAILY_JOB_HOUR = int(os.getenv("DAILY_JOB_HOUR", "8"))
    DAILY_JOB_MINUTE = int(os.getenv("DAILY_JOB_MINUTE", "0"))
    EXPIRY_THRESHOLDS = (90, 60, 30, 7)
    ESCALATION_HOURS = 72
    RECIPROCITY_WINDOW_DAYS = 7
    WASTAGE_MAX_PCT = 2
    STRUCTURING_THRESHOLD = 100
    STRUCTURING_WINDOW_DAYS = 7
    STRUCTURING_MIN_COUNT = 3
    CIRCULAR_WINDOW_DAYS = 14
    VARIANCE_MAX_PCT = 5
    OFF_HOURS_START = 6
    OFF_HOURS_END = 20
    MAX_FAILED_LOGINS = 5
    LOCKOUT_MINUTES = 15
    BCRYPT_ROUNDS = 12

    # Tunable risk weights (Phase 7 reads these; kept in config, not in code).
    RISK_WEIGHTS = {
        "open_flag_low": 2, "open_flag_medium": 5, "open_flag_high": 10,
        "quota_usage": 10, "reciprocity_mismatch": 8, "wastage_ratio": 7,
        "late_renewal": 6, "inspection_variance": 9,
    }


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    RATELIMIT_ENABLED = False
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    NOTIFY_MODE = "mock"
    SCHEDULER_ENABLED = False
    BCRYPT_ROUNDS = 4
    API_TOKENS = {"test-authority-key": "officer@demo.local",
                  "test-company-key": "alpha@demo.local",
                  "test-auditor-key": "aud@demo.local"}
