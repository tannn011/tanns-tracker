# Limitations

- **Synthetic data only.** All companies, licence numbers, quantities and phone numbers are
  fictional. The app is a B.Pharm academic prototype, not an official regulatory system.
- **Legal thresholds are placeholders.** Small/commercial quantities, validity periods,
  form names and rule numbers must be verified against the current Gazette, NDPS Rules and
  CBN/CDSCO notifications before any real use. See `docs/legal_mapping.md`.
- **SQLite by default.** Suitable for local demos; PostgreSQL is configured for production
  via `DATABASE_URL` and `docker-compose.yml`.
- **Click-to-chat WhatsApp in demo mode.** `NOTIFY_MODE=mock` writes to the Outbox and
  provides `wa.me` links that a human must press Send on. Automatic WhatsApp/SMS requires
  Twilio sandbox/live credentials and approved templates.
- **Scheduler needs a running process.** APScheduler runs inside the Flask process; in
  production use a dedicated worker or Celery + Redis and a supervisor.
- **Rule coverage is rule-based, not ML.** The risk score is explainable and tunable in
  `app/config.py`, not a validated predictive model.
- **PDF digest.** The SHA-256 in a PDF footer is the digest of the report *content*
  (headers + rows), not of the PDF binary (which embeds its own digest and QR).
- **No production security review.** Secrets must come from `.env`; use HTTPS, a real WSGI
  server, backups and audited hosting before handling real data.
