"""Poll a trusted local drop directory for complete CSV files."""

import csv
import io
import json
from pathlib import Path
from uuid import uuid4

from flask import current_app
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from .models import db
from .schemas import Event
from .services import ingest

MAX_BYTES = 1024 * 1024
MAX_ROWS = 5000


def parse_file(path):
    with path.open("rb") as stream:
        return parse_csv(stream.read(MAX_BYTES + 1))


def parse_csv(raw):
    # Parse the complete structure before committing any rows.
    if len(raw) > MAX_BYTES:
        raise ValueError("File exceeds 1 MiB")
    reader = csv.DictReader(
        io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
    )
    fields = reader.fieldnames or []
    if sorted(fields) != sorted(Event.model_fields):
        raise ValueError("Expected one column per event field")
    events, errors = [], []
    for index, row in enumerate(reader, 1):
        if index > MAX_ROWS:
            raise ValueError("File exceeds 5000 records")
        try:
            if None in row or None in row.values():
                raise ValueError("Incorrect column count")
            row["value"] = float(row["value"])
            events.append(Event.model_validate(row))
        except ValidationError as exc:
            issue = exc.errors(include_input=False)[0]
            errors.append(
                {"line": reader.line_num, "field": issue["loc"], "error": issue["msg"]}
            )
        except ValueError:
            errors.append(
                {
                    "line": reader.line_num,
                    "error": "Check column count and numeric value",
                }
            )
    if not events and not errors:
        raise ValueError("No data rows")
    return events, errors


def import_file(path):
    try:
        events, errors = parse_file(path)
    except (ValueError, csv.Error) as exc:
        events, errors = [], [{"error": str(exc)}]
    inserted = sum(ingest(event) is not None for event in events)
    result = {
        "source": path.name,
        "inserted": inserted,
        "duplicates": len(events) - inserted,
        "errors": errors,
    }
    folder = path.parent.parent / ("review" if errors else "processed")
    folder.mkdir(exist_ok=True)
    destination = folder / f"{uuid4().hex}.csv"
    destination.with_suffix(".json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    path.rename(destination)
    return result


def poll_csv():
    inbox = Path(current_app.config["CSV_ROOT"]) / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    for path in sorted(inbox.glob("*.csv")):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            import_file(path)
        except (OSError, SQLAlchemyError) as exc:
            db.session.rollback()
            current_app.logger.error(
                "Retrying %s on next scan (%s)", path.name, type(exc).__name__
            )
