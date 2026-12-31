"""Run the scheduler in its own process and receive a real loopback webhook."""

import os
import subprocess
import sys
from queue import Queue
from threading import Thread

from flask import Flask, request
from werkzeug.serving import make_server

from app import create_app
from app.models import db


def test_worker_round_trip(tmp_path):
    receiver = Flask("receiver")
    received = Queue()

    @receiver.post("/events")
    def accept():
        received.put((request.headers["Idempotency-Key"], request.json))
        return "", 204

    server = make_server("127.0.0.1", 0, receiver)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    uri = "sqlite:///" + (tmp_path / "worker.db").as_posix()
    app = create_app({"SQLALCHEMY_DATABASE_URI": uri})
    with app.app_context():
        db.create_all()
        db.engine.dispose()
    client = app.test_client()
    event = {
        "event_id": "trigger",
        "sensor_id": "TT-1",
        "equipment_id": "Tank-1",
        "timestamp": "2025-01-01T12:00:00Z",
        "metric": "temperature",
        "unit": "°C",
        "value": 42,
    }
    assert client.post("/api/v1/readings", json=event).status_code == 201
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "sensor.csv").write_text(
        "event_id,sensor_id,equipment_id,metric,value,unit,timestamp\n"
        "csv-worker,PT-1,Tank-1,pressure,4,bar,2025-01-01T12:00:00Z\n",
        encoding="utf-8",
    )
    env = dict(
        os.environ,
        CSV_ROOT=str(tmp_path),
        DATABASE_URL=uri,
        WEBHOOK_URL=f"http://127.0.0.1:{server.server_port}/events",
    )
    process = subprocess.Popen([sys.executable, "worker.py"], env=env)
    try:
        deliveries = dict(received.get(timeout=20) for _ in range(2))
        assert deliveries["trigger"]["threshold"] == 40
        assert deliveries["csv-worker"]["threshold"] == 3
        assert len(list((tmp_path / "processed").glob("*.json"))) == 1
        assert client.get("/api/v1/reports/daily").json["total"] == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
        process.terminate()
        process.wait(timeout=10)
        with app.app_context():
            db.engine.dispose()
