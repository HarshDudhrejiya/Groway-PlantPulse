from datetime import UTC, datetime

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def now():
    # Persist naive UTC consistently on SQLite and PostgreSQL.
    return datetime.now(UTC).replace(tzinfo=None)


class Record(db.Model):
    __abstract__ = True
    id = db.Column(db.Integer, primary_key=True)

    def json(self):
        def encode(value):
            return value.isoformat() + "Z" if isinstance(value, datetime) else value

        return {c.name: encode(getattr(self, c.name)) for c in self.__table__.columns}


class Reading(Record):
    __tablename__ = "readings"
    event_id = db.Column(db.String(80), unique=True, nullable=False)
    sensor_id = db.Column(db.String(80), index=True, nullable=False)
    equipment_id = db.Column(db.String(80), index=True, nullable=False)
    metric = db.Column(db.String(24), nullable=False)
    value = db.Column(db.Float, nullable=False)
    unit = db.Column(db.String(16), nullable=False)
    timestamp = db.Column(db.DateTime, index=True, nullable=False)
    status = db.Column(db.String(12), nullable=False)
    __table_args__ = (db.Index("ix_metric_time", "metric", "timestamp"),)


class Alert(Record):
    __tablename__ = "alerts"
    reading_id = db.Column(db.ForeignKey("readings.id"), unique=True, nullable=False)
    reading = db.relationship(Reading, lazy="joined")
    threshold = db.Column(db.Float, nullable=False)
    direction = db.Column(db.String(8), nullable=False)
    delivery_status = db.Column(db.String(16), default="pending", nullable=False)
    attempts = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    next_attempt = db.Column(db.DateTime, default=now, index=True)
    last_error = db.Column(db.String(100))

    def json(self):
        return dict(super().json(), reading=self.reading.json())


class Report(Record):
    __tablename__ = "daily_reports"
    report_date = db.Column(db.Date, unique=True, nullable=False)
    summary = db.Column(db.JSON, nullable=False)
    generated_at = db.Column(db.DateTime, nullable=False)

    def json(self):
        return dict(
            super().json(),
            report_date=self.report_date.isoformat(),
            timezone="Asia/Kolkata",
        )
