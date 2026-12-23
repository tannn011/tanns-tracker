# Tann's Tracker v2

> ALL DATA IS SYNTHETIC — FOR ACADEMIC DEMONSTRATION ONLY.

A B.Pharm research prototype that enforces narcotic-drug licensing, movement and expiry
rules. Phases 1–7 are complete: full schema + Alembic, bcrypt/TOTP auth, licence register
and status engine, transaction rules 1–6 and 15, quotas/flags/rules 7–12/reciprocity/
inspections, renewal workflow and notification engine, e-signatures and signed QR-verified
reports, and the explainable risk score with charts and global search. Phase 8 adds the
documentation deliverables and final verification.

## Run locally (SQLite dev)

```bash
cd v2
python -m pip install -r requirements.txt
python seed.py
python run.py
```

After seeding for local dev, record the migration state (seed resets tables):

```bash
$env:FLASK_APP="app:create_app"      # PowerShell
python -m flask db stamp head
python -m flask audit-verify
python -m flask job-run            # manual daily check (Phase 2)
python -m flask reciprocity-run    # manual rule 7 check (Phase 4)
```

Open http://127.0.0.1:5001. `seed.py` prints every Authority's TOTP secret — add it to an
authenticator app, then sign in with `kadamtanush99@gmail.com` / `Tann@0101` and enter the code.

Company users: `company01@demo.local` … `company12@demo.local`; Auditor: `auditor@demo.local`.
All other demo passwords are `Demo@1234`.

## Alembic (Postgres-ready)

```bash
cd v2
set FLASK_APP=app:create_app        # Windows PowerShell: $env:FLASK_APP="app:create_app"
flask db upgrade
flask audit-verify
flask tables
```

With `DATABASE_URL` empty the app uses SQLite; set it to a Postgres URL (or use
`docker-compose up --build`) for the production-shaped setup.

## Tests

```bash
cd v2
pytest -q
```

`tests/test_phase1.py` covers the app factory, bcrypt hashing, Authority TOTP, Company
login without TOTP, lockout, role-scoped queries, and the audit hash chain.
`tests/test_phase2.py` covers date-derived status, manual status reasons, register scoping,
licence creation with substance limits, expiry alert de-duplication, escalation and
Authority-only job access.
`tests/test_phase3.py` has a pass and a fail test for rules 1–6, quota override, rule 15,
role-scoped ledger access, validation/save and the confirmed-record edit block.
`tests/test_phase4.py` covers a pass and a fail test for rules 7–12, the reciprocity job,
inspection variance flags, flag workflow and quota scoping.

## Phase 4 UI and rules

**Quotas** shows utilisation per holder/substance and lets Authority allot new quotas.
**Flags** lists coded rule failures with a review workflow; Authority can move a flag to
UNDER_REVIEW, RESOLVED or ESCALATED with a note. **Inspections** lets an Auditor record a
physical count; `check_variance` compares it with book stock and raises a STOCK_VARIANCE
flag for every out-of-tolerance line. The reciprocity job runs daily at 08:15 and can be
started from the Flags page or `flask reciprocity-run`.

Rules 7–12: RECIPROCITY_MISMATCH, STOCK_VARIANCE, WASTAGE_HIGH, STRUCTURING_PATTERN,
CIRCULAR_TRANSFER and OFF_HOURS_ENTRY. All weights and thresholds live in `app/config.py`.

## Phase 2 UI

Sign in and open **Licences** in the sidebar. Search/filter the register, open a licence to
see its covered substances, limits, audit history and renewals, or create/edit one as an
Authority user. **Run daily check** (Register or CLI) refreshes statuses and creates expiry
alerts; **Notifications** lists and acknowledges them. The scheduler runs the same job daily
at 08:00 while the app is running.

## Phase 3 UI and rules

Open **Ledger → Record transaction**. Fill the form and press **Validate** first: each rule
shows a code, PASS/FAIL, severity and a plain-language reason, plus the projected closing
stock. **Save transaction** blocks on any hard failure, flags soft failures, and writes a
StockLedger row. **Stock balance** shows the append-only running balance. Transaction detail
shows every stored rule result and any flags raised.

Rules implemented in `app/services/rules.py`:

| Code | Meaning |
| --- | --- |
| LICENCE_VALID_AT_TXN | Both parties hold an ACTIVE licence on the transaction date |
| LICENCE_COVERS_SUBSTANCE | Licence lists the substance |
| COUNTERPARTY_CATEGORY | Counterparty licence category is compatible |
| NO_NEGATIVE_STOCK | Closing stock cannot go below zero |
| QUOTA_80 / QUOTA_100 / QUOTA_EXCEEDED | Warn at 80%, flag at 100%, block beyond it (Authority can override with a reason) |
| POSSESSION_LIMIT_EXCEEDED | Closing stock above the licence possession limit raises a flag |
| Rule 15 | Confirmed transactions are immutable; corrections use an ADJUSTMENT with a mandatory reason |

## Phase 5 UI and notifications

**Renewals** implements the full stage workflow (SUBMITTED, SCRUTINY, QUERY_RAISED,
QUERY_REPLIED, APPROVED, REJECTED) with PDF attachments and notifications at each stage.
**Notifications**, **Outbox**, **WhatsApp desk** and **Templates** handle delivery:
`NOTIFY_MODE=mock` stores every message in the Outbox; `sandbox`/`live` with `SMTP_HOST`
and `TWILIO_*` credentials sends real email and Twilio WhatsApp/SMS messages. Failed
messages are retried with exponential backoff (`flask notify-retry` or the Outbox button).

## Phase 6 UI, signatures and signed reports

**Audit trail** is filterable with a *Verify chain integrity* button. CLI: `flask audit verify`
and `flask audit tamper-demo` (tampers one row, shows verification failing, then restores it).
Approvals, rejections, suspensions and cancellations require an **electronic signature**
(re-enter password plus the meaning of the signature), recorded in the chain.

**Reports** provides eight scoped exports: Licence status, Transaction ledger, Alert log,
Quota utilisation, Stock reconciliation, Flag register, Expiry forecast and an INCB-style
annual summary. Every export writes `REPORT_EXPORTED` to the audit log. PDFs carry a QR code
and the content SHA-256; the public `/verify/<id>` page confirms the digest and export time
without exposing report data.

## Phase 7 UI, risk score and search

The dashboard now has an expiry forecast bar chart (12 months), quota utilisation chart,
flags-by-severity panel, recent movements, a role scope strip and an **Authority-only holder
risk leaderboard** (LOW 0–33, MEDIUM 34–66, HIGH 67–100) with a "why this score" breakdown
from `services/risk_service.py`. Company users see their own risk score with reasons.

Global search in the topbar (`/` shortcut) searches licences, holders, batches and transaction
numbers, always scoped to the current role. Flash messages appear as toasts, charts show a
loading skeleton, and print styles keep licence detail pages clean.

## Documentation

- `docs/architecture.md` — system diagram and layering
- `docs/erd.md` — Mermaid entity relationship diagram
- `docs/rules.md` — all 15 rules with codes, logic, examples and risk weights
- `docs/legal_mapping.md` — legal references (each row marked **VERIFY against current Gazette text before citing**)
- `docs/test_plan.md` — test coverage and manual checks
- `docs/limitations.md` — honest scope and security limitations
- `docs/evaluation_template.md` — task-timing sheet and 10-question SUS questionnaire
- `docs/api.md` — JSON API v1, API keys, curl examples and Swagger UI

## JSON API v1

Interactive Swagger UI: `http://127.0.0.1:5001/api/docs`; OpenAPI spec:
`/api/v1/openapi.json`. Send `X-API-Key` (or `Authorization: Bearer <key>`). Demo keys:
`demo-authority-key` (kadamtanush99@gmail.com), `demo-company-key` (company01@demo.local) —
replace via `API_TOKENS` in `.env`. `/api/v1/transactions` uses the same `txn_service` and
`rules.py` as the web UI, so both surfaces enforce identical checks. See `docs/api.md`.

## Live links & deployment

- **GitHub repository:** https://github.com/tannn011/tanns-tracker
- **GitHub Pages showcase:** https://tannn011.github.io/tanns-tracker/
- **Live Flask app (Render):** https://tanns-tracker.onrender.com (see `docs/deployment.md`)

`render.yaml` + `render_start.py` + `Procfile` allow one-click Blueprint deployment of
the full application with a free PostgreSQL database on Render.com.

```bash
docker compose up --build
```

Starts Postgres, MailHog (ephemeral SMTP on port 8025) and the web app on port 5001;
the container runs `flask db upgrade` before starting.

Phase 8 complete — all planned phases delivered.

## What is not in Phase 1

Licence register and expiry job (Phase 2), transaction rules (3–4), renewals and
notifications (5), signed reports (6), risk score and UI polish (7), docs and evaluation
template (8).
