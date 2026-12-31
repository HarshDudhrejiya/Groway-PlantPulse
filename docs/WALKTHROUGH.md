# PlantPulse walkthrough

English narration script for the 3 minute 20 second screen recording. The live dashboard runs on PostgreSQL. The import demonstration uses a separate SQLite database.

## 00:00  PlantPulse in operation

PlantPulse monitors a simulated biogas plant. Five cards show the latest measurements, with the time of the last dashboard update above.

## 00:10  Live pressure

Selecting pressure changes the trend and its units. A new reading arrives every second, rotating through five sensors.

## 00:20  One hour of history

The one hour view shows up to three hundred recent points. Red markers identify measurements beyond the simulated operating range.

## 00:30  A scheduled fault

Every thirty five seconds the simulator raises one measurement above its limit. The alarm banner identifies the affected sensor.

## 00:40  Recovery and acknowledgement

The next normal reading clears that fault. The notification centre keeps recent alerts available for inspection after recovery.

## 00:50  Webhook delivery

The database saves the reading and alert together. A separate scheduled job posts pending alerts to a local receiver and records each attempt.

## 01:00  Sensor history

The readings table pairs each sensor with its equipment and unit. Server sent events prompt the browser to fetch fresh data.

## 01:10  Finding exceptions

Filtering for high values isolates readings above the upper limit. This makes it easier to compare exceptions across equipment.

## 01:20  Temperature investigation

Adding the temperature filter narrows the results further. Export CSV saves the current page for a follow up investigation.

## 01:30  File validation

The upload screen checks a file before saving anything. It accepts up to five thousand rows in a one mebibyte file.

## 01:40  Seven days of readings

The included file contains forty two hundred simulated readings. Each sensor contributes eight hundred and forty observations over seven days.

## 01:50  Gas flow on one day

Choosing a date uses Indian Standard Time. The minimum, average, maximum and breach count now describe just that day.

## 02:00  Exporting a chart

Switching to voltage preserves the date. The red point marks a limit breach. Download PNG saves this filtered chart.

## 02:10  A deliberately invalid row

For this import test we use an isolated database. The smaller file contains two pressure readings and one invalid text value.

## 02:20  Saving valid readings

Importing the valid rows saves two measurements. The rejected row remains visible with its line number for correction.

## 02:30  Replaying the file

Uploading the same file again produces two duplicates and zero new records. Unique event identifiers protect against repeated imports.

## 02:40  Checking the result

The history contains exactly two records. The pressure of three point four five bar exceeds the upper limit of three bar.

## 02:50  Daily reporting

Back on the live dashboard, the report groups measurements by metric and local date. The current day is still in progress.

## 03:00  Sharing the results

Select a day to generate a PDF or Excel workbook. Both exports use the saved readings for that calendar day.

## 03:10  Reproducing the walkthrough

The project includes an isolated demo, a live simulator, sample files and automated tests. All sensor limits are fictional.
