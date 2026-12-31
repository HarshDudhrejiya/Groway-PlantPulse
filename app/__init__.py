import os
from datetime import UTC, datetime, timedelta

import click
from dotenv import load_dotenv
from flask import Flask, abort, render_template, request
from pydantic import ValidationError
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import HTTPException

from .models import Alert, Reading, Report, db, now
from .operations import register_operations
from .schemas import LIMITS, Event, Filters
from .services import IST, daily_stats, ingest, report


def paginate(query, filters):
    page = query.paginate(page=filters.page, per_page=filters.per_page, error_out=False)
    return {
        "items": [item.json() for item in page.items],
        "total": page.total,
        "page": page.page,
        "pages": page.pages,
    }


def create_app(config=None):
    load_dotenv()
    app = Flask(__name__)
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///plantpulse.db"),
        WEBHOOK_URL=os.getenv("WEBHOOK_URL", ""),
        MAX_CONTENT_LENGTH=16384,
        LIVE_SIMULATOR=False,
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
    )
    app.config["CSV_ROOT"] = os.getenv("CSV_ROOT") or os.path.join(
        app.instance_path, "csv"
    )
    app.config.update(config or {})
    db.init_app(app)
    register_operations(app)

    @app.cli.command("init-db")
    def init_db():
        db.create_all()

    @app.cli.command("report")
    @click.argument("day", type=click.DateTime(formats=["%Y-%m-%d"]))
    def generate(day):
        click.echo(report(day.date()).json())

    @app.errorhandler(ValidationError)
    def invalid(exc):
        return {
            "error": "Validation failed",
            "details": exc.errors(
                include_context=False, include_input=False, include_url=False
            ),
        }, 422

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return {"error": exc.description}, exc.code

    @app.errorhandler(SQLAlchemyError)
    def unavailable(exc):
        db.session.rollback()
        app.logger.error("Database error %s", type(exc).__name__)
        return {"error": "Database unavailable"}, 503

    @app.get("/")
    def dashboard():
        return render_template("dashboard.html", live=app.config["LIVE_SIMULATOR"])

    @app.post("/api/v1/readings")
    def create():
        row = ingest(Event.model_validate(request.get_json()))
        if row is None:
            return {"error": "Duplicate event_id"}, 409
        return row.json(), 201

    @app.get("/api/v1/readings/<int:record_id>")
    def detail(record_id):
        return db.get_or_404(Reading, record_id).json()

    @app.get("/api/v1/readings")
    def readings():
        f = Filters.model_validate(request.args.to_dict())
        query = Reading.query
        for key in ("metric", "sensor_id", "equipment_id", "status"):
            if getattr(f, key):
                query = query.filter_by(**{key: getattr(f, key)})
        if f.q:
            query = query.filter(
                or_(
                    *(
                        col.icontains(f.q, autoescape=True)
                        for col in (
                            Reading.sensor_id,
                            Reading.equipment_id,
                            Reading.event_id,
                        )
                    )
                )
            )
        if f.start:
            query = query.filter(
                Reading.timestamp >= f.start.astimezone(UTC).replace(tzinfo=None)
            )
        if f.end:
            query = query.filter(
                Reading.timestamp < f.end.astimezone(UTC).replace(tzinfo=None)
            )
        return paginate(query.order_by(Reading.timestamp.desc(), Reading.id.desc()), f)

    def listing(query):
        if request.args.keys() - {"page", "per_page"}:
            abort(400, "Only pagination parameters are allowed")
        return paginate(query, Filters.model_validate(request.args.to_dict()))

    @app.get("/api/v1/alerts")
    def alerts():
        return listing(Alert.query.order_by(Alert.id.desc()))

    @app.get("/api/v1/reports/daily")
    def reports():
        result = listing(Report.query.order_by(Report.report_date.desc()))
        if app.config["LIVE_SIMULATOR"] and result["page"] == 1:
            today = datetime.now(IST).date()
            result["today"] = {
                "report_date": today.isoformat(),
                "summary": daily_stats(today),
            }
        return result

    @app.get("/api/v1/summary")
    def summary():
        hours = request.args.get("hours", "24")
        if hours not in ("live", "1", "6", "24", "48"):
            abort(400, "Unsupported time window")
        end = now()
        start = end - (
            timedelta(minutes=1) if hours == "live" else timedelta(hours=int(hours))
        )
        metrics = {}
        for metric, (unit, low, high) in LIMITS.items():
            query = Reading.query.filter(
                Reading.metric == metric,
                Reading.timestamp >= start,
                Reading.timestamp <= end,
            )
            rows = (
                query.order_by(Reading.timestamp.desc(), Reading.id.desc())
                .limit(300)
                .all()
            )
            metrics[metric] = {
                "unit": unit,
                "low": low,
                "high": high,
                "points": [
                    [r.timestamp.isoformat() + "Z", r.value, r.status, r.sensor_id]
                    for r in reversed(rows)
                ],
            }
        return {
            "metrics": metrics,
            "start": start.isoformat() + "Z",
            "end": end.isoformat() + "Z",
            "pending": Alert.query.filter_by(delivery_status="pending").count(),
            "webhook": bool(app.config["WEBHOOK_URL"]),
            "database": db.engine.dialect.name,
        }

    return app
