"""APScheduler wrapper. Jobs never run on page load."""
from apscheduler.schedulers.background import BackgroundScheduler

_scheduler = None


def start(app):
    global _scheduler
    if _scheduler is not None or not app.config.get("SCHEDULER_ENABLED"):
        return
    from app.services import expiry_job

    def daily():
        from app.services import notification_service
        with app.app_context():
            expiry_job.run()
            notification_service.retry_failed()

    def reciprocity():
        from app.jobs import reciprocity as reciprocity_job
        with app.app_context():
            reciprocity_job.run()

    scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
    scheduler.add_job(daily, "cron", hour=app.config["DAILY_JOB_HOUR"],
                      minute=app.config["DAILY_JOB_MINUTE"], id="daily_expiry",
                      replace_existing=True)
    scheduler.add_job(reciprocity, "cron", hour=app.config["DAILY_JOB_HOUR"],
                      minute=app.config["DAILY_JOB_MINUTE"] + 15, id="daily_reciprocity",
                      replace_existing=True)
    scheduler.start()
    _scheduler = scheduler
    app.logger.info("Daily expiry job scheduled at %02d:%02d",
                    app.config["DAILY_JOB_HOUR"], app.config["DAILY_JOB_MINUTE"])
