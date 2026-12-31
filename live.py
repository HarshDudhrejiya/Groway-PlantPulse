"""Local PostgreSQL simulator with one scheduler and a loopback webhook."""

import subprocess
import sys
from pathlib import Path
from threading import Thread
from uuid import uuid4

import requests
from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.engine import make_url
from waitress import create_server

from app import create_app
from app.schemas import LIMITS
from scripts.simulate import samples
from scripts.webhook_receiver import app as receiver
from worker import configure_jobs

ROOT = Path(__file__).resolve().parent
BASE = "http://127.0.0.1:5001"


ALARM_SECONDS = 35


def live_samples():
    """Rotate the sensor order after each scheduled alarm."""
    events = samples(sys.maxsize, interval=1, spikes=False, rotate_every=ALARM_SECONDS)
    for tick, event in enumerate(events, start=1):
        if tick % ALARM_SECONDS == 0:
            _, low, high = LIMITS[event["metric"]]
            event["value"] = round(high + (high - low) * 0.1, 2)
        yield event


def start_local_cluster(url):
    directory = ROOT / ".local" / "pg"
    if url.port != 55439 or not directory.is_dir():
        return
    pg_ctl = Path(r"C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe")
    command = [str(pg_ctl), "-D", str(directory)]
    check = [
        str(pg_ctl.with_name("pg_isready.exe")),
        "-h",
        "127.0.0.1",
        "-p",
        "55439",
        "-U",
        url.username,
        "-d",
        url.database,
    ]
    if subprocess.run(check, check=False, capture_output=True).returncode == 2:
        subprocess.run(
            [
                *command,
                "-l",
                str(directory.parent / "pg.log"),
                "-o",
                "-p 55439 -h 127.0.0.1",
                "start",
            ],
            check=True,
        )


def main():
    app = create_app(
        {
            "LIVE_SIMULATOR": True,
            "WEBHOOK_URL": "http://127.0.0.1:5051/events",
            "CSV_ROOT": str(ROOT / "instance" / "live-csv"),
        }
    )
    url = make_url(app.config["SQLALCHEMY_DATABASE_URI"])
    if url.get_backend_name() != "postgresql" or url.host not in (
        "localhost",
        "127.0.0.1",
    ):
        sys.exit(
            "Set DATABASE_URL in .env to a dedicated local PostgreSQL simulator database."
        )
    start_local_cluster(url)
    server = create_server(app, host="127.0.0.1", port=5001, threads=12)
    webhook = create_server(receiver, host="127.0.0.1", port=5051)
    scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
    configure_jobs(app, scheduler, live=True)
    stream = live_samples()
    client = requests.Session()
    client.trust_env = False
    pending = None

    @scheduler.scheduled_job("interval", seconds=1, max_instances=1, coalesce=True)
    def send():
        nonlocal pending
        if pending is None:
            pending = next(stream)
            pending["event_id"] = "sim-" + uuid4().hex
        try:
            response = client.post(BASE + "/api/v1/readings", json=pending, timeout=3)
            if response.status_code in (201, 409):
                pending = None
            else:
                print("Ingestion paused, retrying", response.status_code, flush=True)
        except requests.RequestException as exc:
            print("Retrying", type(exc).__name__, flush=True)

    Thread(target=webhook.run, daemon=True).start()
    scheduler.start()
    print("Live simulator at", BASE, flush=True)
    try:
        server.run()
    finally:
        scheduler.shutdown()
        client.close()
        webhook.close()


if __name__ == "__main__":
    main()
