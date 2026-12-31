"""Browser updates, ingestion controls."""

import csv
from datetime import UTC, date, datetime
from pathlib import Path
from threading import BoundedSemaphore, Condition

from flask import Response, abort, request, send_file

from .exports import download
from .imports import MAX_BYTES, parse_csv
from .schemas import LIMITS
from .services import IST, daily_stats, ingest


class Changes:
    """Coalesce commits for slow clients. Never hold a DB session while streaming."""

    def __init__(self):
        self.lock = Condition()
        self.version = 0
        self.slots = BoundedSemaphore(6)

    def publish(self):
        with self.lock:
            self.version += 1
            self.lock.notify_all()

    def events(self):
        with self.lock:
            seen = self.version
        yield "retry: 3000\ndata: ready\n\n"
        while True:
            with self.lock:
                changed = self.lock.wait_for(
                    lambda previous=seen: self.version != previous, timeout=5
                )
                seen = self.version
            # A standalone scheduler can commit in another process.
            yield "data: changed\n\n" if changed else "data: sync\n\n"


def register_operations(app):
    changes = app.extensions["changes"] = Changes()

    @app.get("/api/v1/events")
    def events():
        if not changes.slots.acquire(blocking=False):
            abort(503, "Stream capacity reached. Use periodic refresh.")
        response = Response(
            changes.events(),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "X-Accel-Buffering": "no",
            },
        )
        response.call_on_close(changes.slots.release)
        return response

    @app.get("/api/v1/imports/sample")
    def sample():
        return send_file(
            Path(app.root_path).parent / "examples" / "readings.csv", as_attachment=True
        )

    @app.post("/api/v1/imports/csv")
    def upload():
        request.max_content_length = MAX_BYTES + 16384
        if request.headers.get("Sec-Fetch-Site") == "cross-site":
            abort(403)
        mode = request.args.get("mode", "validate")
        if mode not in ("validate", "commit"):
            abort(400, "Use validate or commit")
        file = request.files.get("file")
        if not file or not file.filename.lower().endswith(".csv"):
            abort(400, "Choose a CSV file")
        raw = file.stream.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            abort(413)
        try:
            rows, errors = parse_csv(raw)
        except (ValueError, csv.Error) as exc:
            abort(422, str(exc))
        series = {}
        for row in sorted(rows, key=lambda event: event.timestamp):
            key = (row.metric, row.sensor_id, row.equipment_id)
            if key not in series:
                unit, low, high = LIMITS[row.metric]
                series[key] = {
                    "metric": row.metric,
                    "sensor": row.sensor_id,
                    "equipment": row.equipment_id,
                    "unit": unit,
                    "low": low,
                    "high": high,
                    "points": [],
                }
            stamp = row.timestamp.replace(tzinfo=UTC).astimezone(IST)
            series[key]["points"].append([stamp.isoformat(), row.value])
        inserted = None
        if mode == "commit":
            inserted = sum(ingest(event) is not None for event in rows)
        return {
            "mode": mode,
            "series": list(series.values()),
            "valid": len(rows),
            "rejected": len(errors),
            "errors": errors,
            "inserted": inserted,
            "duplicates": None if inserted is None else len(rows) - inserted,
        }

    @app.get("/api/v1/reports/export/<kind>")
    def export_report(kind):
        if kind not in ("pdf", "xlsx"):
            abort(404)
        today = datetime.now(IST).date()
        try:
            day = date.fromisoformat(request.args.get("date", today.isoformat()))
        except ValueError:
            abort(400, "Expected YYYY-MM-DD")
        if day.year < 1970 or day > today:
            abort(400, "Choose a date from 1970 through today")
        stats = daily_stats(day)
        if not stats:
            abort(404, "No readings on this IST date")
        return download(day, stats, kind)
