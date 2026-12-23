"""Flask CLI commands."""
import click
from app.extensions import db
from app.services.audit_service import verify_chain


def register(cli_app):
    @cli_app.cli.command("audit-verify")
    def audit_verify():
        ok, count, problems = verify_chain()
        click.echo(f"Chain {'INTACT' if ok else 'BROKEN'}: {count} entries")
        for p in problems:
            click.echo("  " + p)
        if not ok:
            raise SystemExit(1)

    @cli_app.cli.group("audit")
    def audit_group():
        """Audit-chain commands."""

    @audit_group.command("verify")
    def audit_verify_group():
        ok, count, problems = verify_chain()
        click.echo(f"Chain {'INTACT' if ok else 'BROKEN'}: {count} entries")
        for p in problems:
            click.echo("  " + p)
        if not ok:
            raise SystemExit(1)

    @audit_group.command("tamper-demo")
    def tamper_demo():
        """Tamper with one audit row, show verification failing, then restore it."""
        from app.models import AuditLog
        with cli_app.app_context():
            row = AuditLog.query.order_by(AuditLog.id.desc()).first()
            if row is None:
                click.echo("No audit rows to tamper with.")
                return
            original = row.after_json
            row.after_json = '{"tampered": true}'
            db.session.commit()
            ok, count, problems = verify_chain()
            click.echo(f"After tampering row {row.id}: Chain {'INTACT' if ok else 'BROKEN'}")
            for p in problems:
                click.echo("  " + p)
            row.after_json = original                     # restore so the demo DB stays clean
            db.session.commit()
            ok, count, _ = verify_chain()
            click.echo(f"Restored: Chain {'INTACT' if ok else 'BROKEN'} ({count} entries)")

    @cli_app.cli.command("tables")
    def tables():
        for name in sorted(db.metadata.tables):
            click.echo(name)

    @cli_app.cli.command("job-run")
    def job_run():
        from app.services import expiry_job
        with cli_app.app_context():
            click.echo(str(expiry_job.run()))

    @cli_app.cli.command("reciprocity-run")
    def reciprocity_run():
        from app.jobs import reciprocity
        with cli_app.app_context():
            click.echo(str(reciprocity.run()))

    @cli_app.cli.command("notify-retry")
    def notify_retry():
        from app.services import notification_service
        with cli_app.app_context():
            click.echo(f"Retried {notification_service.retry_failed()} message(s)")
