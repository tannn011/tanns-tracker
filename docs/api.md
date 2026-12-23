# JSON API v1 & Swagger

Base URL: `/api/v1` · Interactive docs: **`/api/docs`** · OpenAPI JSON: `/api/v1/openapi.json`

## Authentication
Send an API key in `X-API-Key` (or `Authorization: Bearer <key>`). Keys are mapped to users
via `API_TOKENS` in `.env` (JSON object `{"key": "user@demo.local"}`). Demo defaults:

| Key | User | Role |
|---|---|---|
| `demo-authority-key` | `kadamtanush99@gmail.com` | AUTHORITY (full scope) |
| `demo-company-key` | `company01@demo.local` | COMPANY (own data only) |

**Replace these before any real use.** CSRF is exempt on `/api/v1` (API-key auth, not cookies),
and the global Flask-Limiter rate limit still applies.

## Endpoints
| Method | Path | Description |
|---|---|---|
| GET | `/health` | Status, version, `NOTIFY_MODE`, synthetic banner (no key) |
| GET | `/licences` | Scoped list; `q`, `status`, `limit`, `offset` |
| GET | `/licences/<id>` | Licence + substance limits (403 if out of scope) |
| GET | `/transactions` | Scoped list; `type`, `status`, `limit`, `offset` |
| POST | `/transactions` | Validate and record using the **same `txn_service` / `rules.py` as the UI**; 201 with rule results or 422 `RULES_BLOCKED` |
| GET | `/stock` | Scoped append-only stock ledger |
| GET | `/flags` | Flag register (AUTHORITY / AUDITOR only) |
| GET | `/reports/<kind>.<fmt>` | Scoped CSV/PDF export (`fmt` = `csv` or `pdf`), returns `X-Report-Id` |

## Example
```bash
curl -H "X-API-Key: demo-authority-key" http://127.0.0.1:5001/api/v1/licences
curl -X POST http://127.0.0.1:5001/api/v1/transactions \
  -H "X-API-Key: demo-company-key" -H "Content-Type: application/json" \
  -d '{"txn_date":"2026-12-22","substance_id":1,"licence_id":1,"quantity":"10","txn_type":"SALE"}'
```
