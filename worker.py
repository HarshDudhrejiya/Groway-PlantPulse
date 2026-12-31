from datetime import datetime, timedelta

from apscheduler.schedulers.blocking import BlockingScheduler

from app import create_app
from app.imports import poll_csv
from app.models import db
from app.services import IST, deliver, report


def configure_jobs(app, scheduler, live=False):
    @scheduler.scheduled_job(
        "interval", seconds=2 if live else 10, max_instances=1, coalesce=True
    )
    def scan():
        with app.app_context():
            poll_csv()

    @scheduler.scheduled_job(
        "interval", seconds=1 if live else 5, max_instances=1, coalesce=True
    )
    def dispatch():
        with app.app_context():
            deliver()

    @scheduler.scheduled_job("cron", hour=0, minute=5, misfire_grace_time=3600)
    def summarize():
        with app.app_context():
            report(datetime.now(IST).date() - timedelta(days=1))

    with app.app_context():
        db.create_all()
    scan()
    summarize()


if __name__ == "__main__":
    scheduler = BlockingScheduler(timezone="Asia/Kolkata")
    configure_jobs(create_app(), scheduler)
    scheduler.start()
