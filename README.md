# PlantPulse

A Python service for ingesting industrial sensor logs, detecting threshold breaches and generating daily summaries. The example site is a simulated biogas plant. All measurements and limits are fictional and must never control real equipment.

[Download the live simulator recording (MP4, 3 min 20 s)](https://github.com/HarshDudhrejiya/Groway-PlantPulse/raw/refs/heads/main/PlantPulse-Voiceover.mp4?download=1&v=live) · [Transcript](docs/WALKTHROUGH.md) · [Architecture and workflow](docs/ARCHITECTURE.md) · [Runbook](docs/RUNBOOK.md)

## Quick start

Extract the ZIP and run these commands from the project folder in Windows PowerShell with Python 3.14 installed. The first install requires internet access.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python demo.py
```

Open [the demo](http://127.0.0.1:5000) or double-click **start-demo.cmd** to perform the same setup. The demo creates a dated SQLite database with 960 historical readings across 48 hours. It disables outbound webhooks. For continuous readings and the rotating 35-second alarm, follow the [PostgreSQL setup](docs/RUNBOOK.md#live-simulator). Stop the chosen process with Ctrl+C.

![PlantPulse monitoring dashboard](docs/dashboard.png)

## Dashboard guide

For a quick check, select [the seven-day CSV](examples/PlantPulse-7days-4200.csv) under **CSV import**. Expect 4,200 valid rows across five sensors and 35 breaches in total. Choose voltage and 26 December 2026 to reproduce [this chart](docs/voltage.png). Preview leaves the database unchanged.

| Control | What to try |
|---|---|
| Overview | Select a sensor and hover over the trend. Each metric shows the latest 300 points in the selected window. In the demo, Waiting for data means the historical readings have aged. |
| Readings | Search for Digester or filter by status. Export CSV saves the current page. |
| CSV import | Select a file to preview its valid readings. Choose a sensor and IST date to see minimum, average, maximum and breaches in red. Download PNG saves the filtered chart. The preview includes duplicates, while Import valid rows skips existing event IDs. Select the file again after a reload to rebuild its chart. |
| Sensor alarms | Temperature 30–40 °C, pressure 1–3 bar, gas flow 100–200 m³/h, pH 6.5–8 and voltage 210–250 V are the simulated normal ranges, including the endpoints. A reading outside its range starts the siren. |
| Alerts | Inspect the stored delivery history, including the receiver response and retry count. |
| Reports | Select an IST calendar date with readings and download a PDF or Excel workbook. Both use current database totals for that date. |

Keep the dashboard open. If the browser blocks automatic audio, click Enable alarm once. Sound and speech depend on browser permissions, installed voices and device audio. Each card uses the latest reading for its metric. Measurements older than 60 seconds cannot start or clear a fault. The siren continues until all active faults recover or are acknowledged with Silence alarm. A new fault, a reversal of direction or a repeat after recovery triggers it again. Disable alarm mutes the tab. These demonstration alerts are unsuitable for safety-critical monitoring.

## Design decisions

Flask validates JSON and CSV through a shared Pydantic schema. The service saves each reading and any alert in one transaction. A single scheduler handles webhook retries and daily reports. UTC storage keeps incoming timestamps comparable. Reports and chart dates follow Asia/Kolkata.

The dashboard assumes one primary sensor per metric. The CSV viewer separates sensors and equipment. Delivery can repeat after an interruption, so receivers should deduplicate by event ID. See the [architecture](docs/ARCHITECTURE.md) for the limits of this design.

## Verification

The local suite passed 45 tests, including a worker process with a real loopback webhook. A second run passed the 43 API tests against PostgreSQL 18. The [runbook](docs/RUNBOOK.md#verification) gives the commands and the [CI workflow](.github/workflows/tests.yml) repeats these checks.

## Scope

This assessment runs on loopback without authentication. Do not expose it to public networks. Before deploying, add device authentication, access controls, signed webhooks, migrations and retention policies. Run one worker only. A disabled webhook leaves alerts pending, and enabling it later dispatches the backlog. Use only an authorized receiver.
