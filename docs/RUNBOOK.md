# PlantPulse runbook

Install dependencies using the [quick start](../README.md#quick-start). Commands below use Windows PowerShell. Keep all services on loopback.

## Live simulator

1. Start a local PostgreSQL instance. PostgreSQL 18 was used for testing. Create a dedicated empty database named groway_monitor and give its owner permission to create tables.
2. If .env does not exist, copy .env.example to .env. Uncomment DATABASE_URL and replace the example username, password and port with your own. URL-encode reserved password characters. Keep .env private.
3. Check that ports 5001 and 5051 are free. Start the simulator and allow five seconds for all five sensors to report. If the database connection fails, check that the PostgreSQL service is running and the role can connect.


Every 35 seconds the simulator sends one high reading. The five sensors take turns. The next reading for that sensor normally clears the alarm about four seconds later. These simulated breaches appear in alerts and reports. Keep the dashboard open and click **Enable alarm** if prompted for sound.

On Windows, run **start-live.cmd** or execute `.venv\Scripts\python live.py`. Open [the live dashboard](http://127.0.0.1:5001). The process starts the API, one scheduler, a simulator and a local webhook receiver on port 5051. Use this mode separately from the standalone worker and receiver.

One simulated event goes through the REST endpoint each second, rotating across five sensors. IDs start with sim-. The dashboard uses Server-Sent Events. Live shows the last minute. Reports includes an in-progress IST aggregate and stored daily reports. Webhooks go to the local receiver only. Drop completed CSV files in instance/live-csv/inbox for a two-second scan interval. Press Ctrl+C in the live terminal to stop. Stored readings survive restart. An uninterrupted day creates approximately 86,400 rows. Plan disk space accordingly.

## Standalone API and worker

Stop the isolated demo first. Use the virtual environment from the README. Skip this section while live.py is running. For PostgreSQL, create an empty groway_monitor database owned by your application role. Copy .env.example to .env and uncomment DATABASE_URL with the correct credentials. URL-encode special characters in passwords. Leaving it commented selects SQLite. Keep WEBHOOK_URL pointed at the local test receiver.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
# Edit .env before continuing
.\.venv\Scripts\python run.py
```

The server initializes the tables automatically. Start each of the following commands in a separate terminal in the project folder. Run the simulator before starting the worker so its startup report includes the historical samples.

```powershell
.\.venv\Scripts\python scripts/webhook_receiver.py
.\.venv\Scripts\python scripts/simulate.py --count 960
.\.venv\Scripts\python worker.py
```

Check the dashboard footer for the selected database. Inspect **Alerts** for delivery outcomes and **Reports** for yesterday's aggregates. Use the following commands for a live stream or to rebuild a report after backfilling a date. Run the Flask command with the same database configuration as the server.

```powershell
.\.venv\Scripts\python scripts/simulate.py --count 100 --interval 2
.\.venv\Scripts\python -m flask --app app report 2026-12-30
```

## Automated CSV drop

The full worker scans `instance/csv/inbox` at startup and every 10 seconds. To try the assessment scenario, start the complete service above and run the following from the project root.

```powershell
Copy-Item examples/readings.csv instance/csv/inbox/sample.part
Rename-Item instance/csv/inbox/sample.part sample.csv
Start-Sleep -Seconds 12
Get-Content instance/csv/review/*.json
Invoke-RestMethod 'http://127.0.0.1:5000/api/v1/readings?q=csv-'
```

On first import, expect two saved readings, one high-pressure webhook and one invalid value on line 4. The sample is historical. Use the Readings tab and search for `csv-` to see it. Run the report command with 2026-01-01 to summarize this sample. Repeating the import skips both saved events.

Supply UTF-8 files with the [sample headers](examples/readings.csv), up to 1 MiB and 5,000 rows. Rename completed files to .csv inside the inbox to prevent partial reads. The worker archives clean files under processed and files with errors under review. Each original has a JSON receipt with counts and error locations. Set CSV_ROOT to change the parent directory.

## Verification

```powershell
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q
# Optional second run against a dedicated PostgreSQL test database
$env:TEST_DATABASE_URL = 'postgresql+psycopg://user:password@localhost:5432/plantpulse_test'
.\.venv\Scripts\python -m pytest -q tests/test_api.py
```
