from datetime import UTC, datetime, time, timedelta, timezone

import requests
from flask import current_app
from sqlalchemy import case, func
from sqlalchemy.exc import IntegrityError

from .models import Alert, Reading, Report, db, now
from .schemas import LIMITS

IST = timezone(timedelta(hours=5, minutes=30))


def ingest(event):
    _, low, high = LIMITS[event.metric]
    status = "low" if event.value < low else "high" if event.value > high else "normal"
    row = Reading(**event.model_dump(), status=status)
    db.session.add(row)
    if status != "normal":
        db.session.add(
            Alert(
                reading=row,
                direction=status,
                threshold=low if status == "low" else high,
            )
        )
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        if Reading.query.filter_by(event_id=event.event_id).first():
            return None
        raise
    current_app.extensions["changes"].publish()
    return row


def daily_stats(day):
    start = datetime.combine(day, time.min, IST).astimezone(UTC).replace(tzinfo=None)
    stats = (
        db.session.query(
            Reading.metric,
            func.count(),
            func.min(Reading.value),
            func.max(Reading.value),
            func.avg(Reading.value),
            func.sum(case((Reading.status != "normal", 1), else_=0)),
        )
        .filter(
            Reading.timestamp >= start, Reading.timestamp < start + timedelta(days=1)
        )
        .group_by(Reading.metric)
        .all()
    )
    return {
        metric: {
            "count": n,
            "min": lo,
            "max": hi,
            "avg": round(avg, 3),
            "alerts": alerts,
            "unit": LIMITS[metric][0],
        }
        for metric, n, lo, hi, avg, alerts in stats
    }


def report(day):
    data = daily_stats(day)
    row = Report.query.filter_by(report_date=day).first() or Report(report_date=day)
    row.summary, row.generated_at = data, now()
    db.session.add(row)
    db.session.commit()
    current_app.extensions["changes"].publish()
    return row


def deliver():
    url = current_app.config["WEBHOOK_URL"]
    if not url:
        return
    # One scheduler instance. A crash before commit can replay the same alert.
    pending = Alert.query.filter(
        Alert.delivery_status == "pending", Alert.next_attempt <= now()
    )
    for alert in pending.order_by(Alert.next_attempt).limit(20).all():
        payload = alert.json()
        key = alert.reading.event_id
        db.session.commit()  # release the connection before the network call
        error = None
        try:
            response = requests.post(
                url,
                json=payload,
                timeout=(2, 4),
                allow_redirects=False,
                headers={"Idempotency-Key": key},
            )
            if not 200 <= response.status_code < 300:
                error = f"HTTP {response.status_code}"
        except requests.RequestException as exc:
            error = type(exc).__name__
        alert.attempts += 1
        alert.last_error = error
        alert.next_attempt = None
        if not error:
            alert.delivery_status = "delivered"
        elif alert.attempts >= 5:
            alert.delivery_status = "failed"
        else:
            alert.next_attempt = now() + timedelta(
                seconds=5 * 2 ** (alert.attempts - 1)
            )
        db.session.commit()
        current_app.extensions["changes"].publish()
