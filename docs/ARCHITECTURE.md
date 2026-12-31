# Architecture and operational trade-offs

## Workflow

```text
Simulator or device ── JSON ──────► Flask API ───────────┐
                                                         │
CSV inbox ── scheduled scan ─┐                           │
                             ├──► CSV parser ── import ──┤
Dashboard ── CSV upload ─────┘        │                  │
    ▲                                 │                  ▼
    └──────── validated preview ──────┘         Shared ingestion
                                                         │
                                              Reading + optional alert
                                                         ▼
                                                PostgreSQL / SQLite
                                                         │
                                                   Pending alerts
                                                         ▼
Webhook receiver ◄──────── HTTP POST ───────── APScheduler worker
```

Pydantic validates both JSON and CSV readings. The dashboard requests filtered data and summaries from Flask and receives update signals through Server-Sent Events (SSE). The worker saves delivery results and daily reports in the same database.

## Workload and assumptions

A single process generates one simulated event per second. The live scheduler rotates the sensor order after every 35 successful ticks and generates one high measurement per cycle. Retries can delay the next alarm. No device connection or real operating limits are assumed. The browser evaluates fresh readings, so audio requires an open tab with audio permission. Historical imports can create stored alerts without starting the siren.

The demo uses a dated SQLite file for repeatable local setup. The live path uses PostgreSQL to handle simultaneous ingestion, dashboard reads and scheduled delivery. A standalone worker scans the CSV inbox every ten seconds. In live mode the scheduler scans every two seconds.

## Write path

The app factory configures Flask and SQLAlchemy. Event validation rejects unknown fields and inconsistent units. Ingestion compares the validated number with the configured range. A unique event ID enforces duplicate protection even when requests race. The reading and optional alert commit together. A unique foreign key limits each reading to one alert. Indexes support timestamp, metric and sensor queries.

## CSV preview and recovery

Validation accepts UTF-8 files up to 1 MiB with at most 5,000 rows. The upload endpoint returns valid points grouped by metric, sensor and equipment, ordered by timestamp. An in-memory chart can filter dates and export a PNG without storing another copy of the upload. Closing the page discards the preview. Import submits the file again and checks event IDs against saved rows. A duplicate can therefore contribute to preview statistics without creating a new reading.


The worker checks encoding, headers, CSV syntax and size before writing any records. It parses numeric CSV text before applying the shared Event schema. Invalid measurements are listed in a receipt while valid rows commit independently. This permits partial success for mixed batches. If database or filesystem access fails mid-import, the next scan replays the file. Previously committed event IDs are counted as duplicates on replay. Corrections to a saved measurement require a new event ID.

## Delivery guarantees

Alerts serve as a transactional outbox. Every five seconds in standalone mode or every second in live mode, one worker selects up to 20 due alerts. It releases its database connection before POSTing. Connection and read timeouts are two and four seconds. A failed attempt schedules another after 5, 10, 20 or 40 seconds. Five unsuccessful attempts mark the record failed for operator review.

A crash after the receiver accepts a message but before the worker commits can cause a replay. Receivers should deduplicate. The sample receiver prints incoming messages for inspection. Multiple worker processes would need atomic row claiming and expiring leases.

## Reporting

The service stores UTC timestamps and converts IST date boundaries into a half-open UTC interval. SQL groups by metric to prevent averaging different units. The worker regenerates yesterday on startup and again at 00:05 IST daily. A unique report date makes sequential reruns safe. For longer outages or late events, run the report command for each affected day.

## Limitations

The browser needs one-way update signals. Server-Sent Events provide them using standard HTTP. In-process commits notify a condition variable after database success. An idle stream emits a sync signal every five seconds so changes made by a separate worker also appear. A reconnect fetches the latest snapshot. No database connection is held while waiting. The local Waitress server uses 12 threads and allows six streams per process to reserve request capacity. The UI falls back to periodic refresh on disconnect. Larger deployments should use shared messaging and asynchronous streaming.


This example assumes one primary sensor per metric in the dashboard. Adding several sensors of the same type combines their points on one chart. Use exact sensor filters in the history API to inspect each separately. For larger deployments, partition measurements by date, add cursor pagination and downsample chart series. Keep thresholds versioned per equipment and audit configuration changes.
