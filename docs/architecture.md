# Tann's Tracker v2 — Architecture

```mermaid
flowchart LR
  Browser -->|HTTP| Flask
  subgraph Flask["Flask app factory (app/__init__.py)"]
    Auth["auth + TOTP (bcrypt)"] --> Guards["Role guards & scope"]
    Routes["Routes: main, licences, renewals, ledger, compliance, comms, admin, api"]
    Services["Services: rules, status_engine, expiry_job, notification_service,
              risk_service, report_service, audit_service, settings_service, txn_service"]
    Jobs["APScheduler: 08:00 expiry/retry, 08:15 reciprocity"]
    Routes --> Services
    Guards --> Routes
    Jobs --> Services
  end
  Services --> DB[("SQLite dev / PostgreSQL prod")]
  Services --> Outbox[("Outbox log")]
  Services --> Audit[("Hash-chained audit_log")]
  Services --> PDF["reportlab + qrcode → signed PDF"]
  Browser -.->|"/verify/<id>"| Verify["Public digest verification"]
  Verify --> DB
  Services -.->|"mock | sandbox | live"| SMTP["SMTP"]
  Services -.->|"Twilio"| WA["WhatsApp / SMS"]
```

## Layering
- **Templates (`app/templates`)** — server-rendered Jinja on Bootstrap 5 + local `app.css` / `app.js`.
- **Routes (`app/routes`)** — thin HTTP layer: request parsing, role checks, flashes and redirects.
- **Services (`app/services`)** — all business logic; both UI and future JSON API call the same
  `rules.py`, `status_engine.py`, `notification_service.py` and `report_service.py`.
- **Jobs (`app/jobs`)** — APScheduler only; no checks run on page load.
- **Extensions (`app/extensions.py`)** — db, migrate, csrf, login_manager, limiter.

## Data integrity
Every state-changing event writes an `AuditLog` row with
`hash = SHA256(prev_hash + canonical_json(record))`. Stock ledger, rule results, audit log
and outbox rows are append-only; corrections are new ADJUSTMENT rows.

## Modes
`NOTIFY_MODE=mock` stores all email/SMS/WhatsApp messages in `outbox` (no network calls).
`sandbox` or `live` with SMTP/Twilio credentials sends real messages. The active mode is shown
in the topbar.
