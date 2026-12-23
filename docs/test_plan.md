# Test plan

## Run
```bash
cd v2
pytest -q                       # 71 tests across phases 1–7 + JSON API
pytest --cov=app --cov-report=term-missing   # coverage report (requires pytest-cov)
flask audit verify              # audit-chain integrity on the demo DB
flask audit tamper-demo         # intentionally breaks then restores one row
```

## Coverage by phase
| Phase | Focus | Test module |
|---|---|---|
| 1 | App factory, bcrypt, Authority TOTP, company login, lockout, role scope, audit chain | `tests/test_phase1.py` |
| 2 | Date-derived status, manual status reasons, register scope, coverage/limits, expiry dedup and escalation | `tests/test_phase2.py` |
| 3 | Pass + fail for rules 1–6, quota override, Rule 15 immutability, ledger RBAC | `tests/test_phase3.py` |
| 4 | Pass + fail for rules 7–12, reciprocity job, inspection variance flags, flag workflow | `tests/test_phase4.py` |
| 5 | Templates, mock delivery, retry with backoff, escalation, full renewal workflow, WhatsApp desk | `tests/test_phase5.py` |
| 6 | Audit verify/tamper, e-signatures, CSV row match, PDF digest, public verify | `tests/test_phase6.py` |
| 7 | Risk score LOW/HIGH with breakdown, dashboard charts, global search scoping | `tests/test_phase7.py` |
| API | API-key auth, role scoping, shared rules on POST, report export, OpenAPI | `tests/test_api.py` |

## Manual checks
1. Sign in as Authority (TOTP), Company and Auditor; verify sidebar items and 403s.
2. Create/edit a licence, run the daily check, acknowledge an alert.
3. Validate and save a transaction; inspect rule results and stock balance.
4. Apply for renewal as Company; raise a query, reply, approve with e-signature as Authority.
5. Export CSV and signed PDF; scan the QR and check `/verify/<id>`.
6. In `mock` mode inspect Outbox; with Twilio sandbox credentials test one real WhatsApp message.

## Acceptance criteria
- A Company user can never read or export another company's data.
- Auditor is read-only except inspection findings.
- Confirmed transactions cannot be edited.
- Audit verification detects any single-row tamper.
- Every rule has at least one pass and one fail test.
