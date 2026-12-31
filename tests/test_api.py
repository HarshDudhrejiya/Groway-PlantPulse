import json
import os
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest
import requests
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import create_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from app import create_app
from app.imports import poll_csv
from app.models import Alert, Reading, Report, db, now
from app.services import deliver, report

URL = "/api/v1/readings"
EVENT = {
    "event_id": "event1",
    "sensor_id": "TT-1",
    "equipment_id": "Digester-1",
    "metric": "temperature",
    "unit": "°C",
    "value": 42,
    "timestamp": "2025-01-01T18:30:00Z",
}


@pytest.fixture
def client():
    uri = os.getenv("TEST_DATABASE_URL", "sqlite://")
    config = {
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": uri,
        "WEBHOOK_URL": "http://localhost/events",
    }
    if uri.startswith("postgresql"):
        schema = "test_" + uuid4().hex
        engine = create_engine(uri)
        with engine.begin() as conn:
            conn.execute(CreateSchema(schema))
        config["SQLALCHEMY_ENGINE_OPTIONS"] = {
            "connect_args": {"options": "-csearch_path=" + schema}
        }
    app = create_app(config)
    try:
        with app.app_context():
            db.create_all()
            yield app.test_client()
            db.session.remove()
            db.engine.dispose()
    finally:
        if uri.startswith("postgresql"):
            with engine.begin() as conn:
                conn.execute(DropSchema(schema, cascade=True))
            engine.dispose()


@pytest.mark.parametrize(
    "changes",
    [
        {"sensor_id": ""},
        {"event_id": "<invalid>"},
        {"value": True},
        {"value": "42"},
        {"timestamp": 1234567890},
        {"value": float("inf")},
        {"unit": "V"},
        {"metric": "unknown"},
        {"extra": 1},
        {"timestamp": "2020-01-01T00:00:00"},
        {"timestamp": "2099-01-01T00:00:00Z"},
        {"metric": "ph", "unit": "pH", "value": 15},
    ],
)
def test_reject_bad_measurement(client, changes):
    assert client.post(URL, json=EVENT | changes).status_code == 422
    assert client.get(URL).json["total"] == 0


@pytest.mark.parametrize(
    "value,status", [(30, "normal"), (40, "normal"), (29, "low"), (41, "high")]
)
def test_boundary_and_replay(client, value, status):
    event = EVENT | {"value": value}
    response = client.post(URL, json=event)
    assert response.status_code == 201
    assert response.json["status"] == status
    assert client.post(URL, json=event).status_code == 409
    assert client.get(URL + "/" + str(response.json["id"])).json == response.json
    assert client.get("/api/v1/alerts").json["total"] == int(status != "normal")


def test_http_errors(client):
    assert client.post(URL, data="{}").status_code == 415
    assert (
        client.post(URL, data="{", content_type="application/json").status_code == 400
    )
    assert client.post(URL, json={}).status_code == 422
    assert client.post(URL, json={"abc": "x" * 17000}).status_code == 413
    assert client.get(URL + "/999").status_code == 404


@pytest.mark.parametrize(
    "query",
    ["page=0", "per_page=101", "metric=bad", "status=bad", "start=bad", "other=foo"],
)
def test_invalid_query(client, query):
    assert client.get(URL + "?" + query).status_code == 422


def test_filters(client):
    for i in range(3):
        client.post(URL, json=EVENT | {"event_id": str(i)})
    result = client.get(
        URL,
        query_string={
            "q": "digester",
            "sensor_id": "TT-1",
            "metric": "temperature",
            "start": "2025-01-02T00:00:00+05:30",
            "status": "high",
            "page": 2,
            "per_page": 1,
        },
    )
    assert result.json["total"] == 3
    assert result.json["items"][0]["event_id"] == "1"
    assert client.get(URL + "?end=2025-01-01T18:30:00Z").json["total"] == 0
    assert client.get(URL + "?q=%25").json["total"] == 0


def test_report_ist_midnight_and_rerun(client):
    day = date(2025, 1, 2)
    assert report(day).summary == {}
    client.post(URL, json=EVENT)
    client.post(
        URL, json=EVENT | {"event_id": "before", "timestamp": "2025-01-01T18:29:59Z"}
    )
    client.post(URL, json=EVENT | {"event_id": "second", "value": 36})
    assert report(day).summary["temperature"] == {
        "count": 2,
        "min": 36,
        "max": 42,
        "avg": 39,
        "alerts": 1,
        "unit": "°C",
    }
    assert Report.query.count() == 1
    assert (
        client.get("/api/v1/reports/daily").json["items"][0]["report_date"]
        == "2025-01-02"
    )


def test_retry_then_success(client, monkeypatch):
    client.post(URL, json=EVENT)
    send = Mock(side_effect=[requests.Timeout(), Mock(status_code=204)])
    monkeypatch.setattr(requests, "post", send)
    deliver()
    deliver()
    alert = Alert.query.one()
    assert alert.attempts == 1 and alert.last_error == "Timeout"
    alert.next_attempt = now()
    db.session.commit()
    deliver()
    assert alert.delivery_status == "delivered" and alert.attempts == 2
    assert send.call_args.kwargs["headers"]["Idempotency-Key"] == EVENT["event_id"]


def test_retry_exhaustion(client, monkeypatch):
    client.post(URL, json=EVENT)
    send = Mock(return_value=Mock(status_code=503))
    monkeypatch.setattr(requests, "post", send)
    for _ in range(6):
        alert = Alert.query.one()
        alert.next_attempt = now() - timedelta(seconds=1)
        db.session.commit()
        deliver()
    assert send.call_count == 5
    assert alert.delivery_status == "failed"


def test_live_view(client):
    client.application.config["LIVE_SIMULATOR"] = True
    current = now()
    for i in (0, 120):
        event = EVENT | {
            "event_id": str(i),
            "timestamp": (current - timedelta(seconds=i)).isoformat() + "Z",
        }
        assert client.post(URL, json=event).status_code == 201
    data = client.get("/api/v1/summary?hours=live").json
    assert len(data["metrics"]["temperature"]["points"]) == 1
    today = client.get("/api/v1/reports/daily").json["today"]
    assert today["summary"]["temperature"]["count"] >= 1
    assert Report.query.count() == 0


def test_sse_commit(client):
    stream = client.get("/api/v1/events", buffered=False)
    try:
        assert stream.mimetype == "text/event-stream"
        assert b"ready" in next(stream.response)
        assert client.post(URL, json=EVENT).status_code == 201
        assert b"changed" in next(stream.response)
    finally:
        stream.close()


def test_stream_capacity_released(client):
    streams = [client.get("/api/v1/events", buffered=False) for _ in range(6)]
    assert client.get("/api/v1/events", buffered=False).status_code == 503
    for stream in streams:
        stream.close()
    response = client.get("/api/v1/events", buffered=False)
    assert response.status_code == 200
    response.close()


def test_csv_upload(client):
    sample = client.get("/api/v1/imports/sample")
    content = sample.data
    sample.close()

    def upload(mode):
        return client.post(
            "/api/v1/imports/csv?mode=" + mode,
            data={"file": (BytesIO(content), "logs.csv")},
        ).json

    preview = upload("validate")
    assert preview["valid"] == 2 and preview["errors"][0]["line"] == 4
    assert preview["series"] == [
        {
            "metric": "pressure",
            "sensor": "PT-202",
            "equipment": "Compressor-02",
            "low": 1,
            "high": 3,
            "unit": "bar",
            "points": [
                ["2026-01-01T08:00:00+05:30", 2.1],
                ["2026-01-01T08:05:00+05:30", 3.45],
            ],
        }
    ]
    assert Reading.query.count() == 0
    assert upload("commit")["inserted"] == 2
    assert upload("commit")["duplicates"] == 2
    assert Alert.query.count() == 1


@pytest.mark.parametrize(
    "filename,content,code",
    [
        ("bad.exe", b"oops", 400),
        ("broken.csv", b"xxx", 422),
        ("big.csv", b"a" * 1048577, 413),
        ("invalid.csv", b"\xff", 422),
    ],
)
def test_csv_bad_upload(client, filename, content, code):
    response = client.post(
        "/api/v1/imports/csv?mode=commit", data={"file": (BytesIO(content), filename)}
    )
    assert response.status_code == code
    assert Reading.query.count() == 0


def test_report_formats(client):
    client.post(URL, json=EVENT)
    base = "/api/v1/reports/export/"
    assert client.get(base + "pdf?date=invalid").status_code == 400
    assert client.get(base + "pdf?date=2025-01-01").status_code == 404
    pdf = client.get(base + "pdf?date=2025-01-02")
    assert "Temperature" in PdfReader(BytesIO(pdf.data)).pages[0].extract_text()
    excel = client.get(base + "xlsx?date=2025-01-02")
    book = load_workbook(BytesIO(excel.data))
    assert list(book.active.values)[3] == ("Temperature", "°C", 1, 42, 42, 42, 1)
    book.close()


def test_dashboard(client):
    assert client.get("/").status_code == 200
    client.post(URL, json=EVENT | {"timestamp": now().isoformat() + "Z"})
    assert (
        client.get("/api/v1/summary").json["metrics"]["temperature"]["points"][0][1]
        == 42
    )


def test_csv_mixed_and_replay(client, tmp_path):
    client.application.config["CSV_ROOT"] = tmp_path
    poll_csv()
    source = tmp_path / "inbox" / "batch.csv"
    for attempt in range(2):
        source.write_bytes(Path("examples/readings.csv").read_bytes())
        poll_csv()
        assert not source.exists()
        assert client.get(URL).json["total"] == 2
        assert Alert.query.count() == 1
        receipts = [
            json.loads(p.read_text()) for p in (tmp_path / "review").glob("*.json")
        ]
        assert len(receipts) == attempt + 1
        assert all(r["errors"][0]["line"] == 4 for r in receipts)
    assert sorted(r["duplicates"] for r in receipts) == [0, 2]


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"wrong,header\n",
        b"\xff",
        b"x" * (1024 * 1024 + 1),
        Path("examples/readings.csv").read_bytes() + b'\n"unterminated',
    ],
)
def test_csv_corruption(client, tmp_path, content):
    client.application.config["CSV_ROOT"] = tmp_path
    poll_csv()
    source = tmp_path / "inbox" / "bad.csv"
    source.write_bytes(content)
    poll_csv()
    assert not source.exists()
    assert client.get(URL).json["total"] == 0
    assert next((tmp_path / "review").glob("*.csv")).read_bytes() == content
