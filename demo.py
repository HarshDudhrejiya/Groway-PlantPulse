"""One-command isolated demo. Never sends webhooks to configured destinations."""

from datetime import datetime, timedelta

from waitress import serve

from app import create_app
from app.models import Reading, db
from app.schemas import Event
from app.services import IST, ingest, report
from scripts.simulate import samples

if __name__ == "__main__":
    today = datetime.now(IST).date()
    app = create_app(
        {"SQLALCHEMY_DATABASE_URI": f"sqlite:///demo-{today}.db", "WEBHOOK_URL": ""}
    )
    with app.app_context():
        db.create_all()
        if not Reading.query.first():
            for event in samples(960):
                ingest(Event.model_validate(event))
        report(today - timedelta(days=1))
    print("Demo at http://127.0.0.1:5000", flush=True)
    serve(app, host="127.0.0.1", port=5000, threads=12)
