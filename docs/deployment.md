# Deployment: GitHub Pages + Render

## 1. GitHub Pages showcase (static link from GitHub)
Already configured to serve `docs/site/` from `master`:

**https://tannn011.github.io/tanns-tracker/**

To verify or change: repository → **Settings → Pages → Build and deployment** →
Source: *Deploy from a branch* → Branch `master`, folder `/docs/site` → Save.
GitHub publishes within ~1 minute. This page shows the screenshots, rules and
documentation links; it does not run Python.

## 2. Live Flask application on Render (free, permanent https link)
The repository includes `render.yaml`, `Procfile`, `render_start.py` and `gunicorn`,
so no code changes are needed:

1. Sign in at **https://render.com** with your GitHub account (`tannn011`).
2. Click **New + → Blueprint** (or **Web Service**) and select
   **`tannn011/tanns-tracker`**.
3. Render reads `render.yaml` and creates:
   - a **PostgreSQL** database (`tanns-tracker-db`),
   - a **Web Service** (`tanns-tracker`) with `SECRET_KEY`, `NOTIFY_MODE=mock`,
     `TOTP_ENFORCED=true` and `DATABASE_URL` wired automatically.
4. Click **Apply / Create Web Service**. Startup runs `render_start.py`
   (creates tables, default templates and the synthetic Faker demo data if empty),
   then starts Gunicorn.
5. Your live link appears as **https://tanns-tracker.onrender.com**.

### Sign in on the deployed app
Authority: `tanush@demo.local` / `Demo@1234` + TOTP secret printed by `seed.py`
(`556345LIALRFWCD2RBBQN6TZX3BGQBGF` for Tanush). Company:
`company01@demo.local` / `Demo@1234`. Auditor: `auditor@demo.local` / `Demo@1234`.

> Free-tier Render services sleep after inactivity and use ephemeral filesystem;
> all persistent data lives in the Render PostgreSQL database. `NOTIFY_MODE=mock`
> means no real email/WhatsApp messages are sent — set SMTP/Twilio env vars and
> `NOTIFY_MODE=sandbox` when you want live delivery.

## 3. Alternative: PythonAnywhere
If you prefer PythonAnywhere: clone `https://github.com/tannn011/tanns-tracker.git`,
create a virtualenv, `pip install -r requirements.txt`, set `DATABASE_URL` and
`SECRET_KEY`, point a WSGI file at `app:create_app()`, and reload — link becomes
`https://<username>.pythonanywhere.com`.
