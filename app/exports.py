"""Generate daily snapshots directly from validated readings."""

from datetime import datetime
from io import BytesIO

from flask import send_file
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from .services import IST

HEADERS = ["Metric", "Unit", "Readings", "Minimum", "Average", "Maximum", "Breaches"]


def excel(buffer, title, rows, stamp):
    book = Workbook()
    sheet = book.active
    sheet.title = "Daily operations"
    sheet.append([title])
    sheet.append([stamp])
    sheet.append(HEADERS)
    for row in rows:
        sheet.append(row)
    sheet.freeze_panes = "C4"
    sheet.auto_filter.ref = f"A3:G{sheet.max_row}"
    for i in (1, 2):
        sheet.merge_cells(start_row=i, start_column=1, end_row=i, end_column=7)
    for i in range(1, 8):
        sheet.column_dimensions[get_column_letter(i)].width = 22 if i == 1 else 16
    for line in sheet:
        first = line[0].row
        sheet.row_dimensions[first].height = 23
        for cell in line:
            cell.font = Font(
                name="Calibri",
                bold=first <= 3,
                color="FFFFFF" if first <= 3 else "122B40",
            )
            color = (
                "14334A"
                if first < 3
                else "087765"
                if first == 3
                else "EFF6F8"
                if first % 2 == 0
                else "FFFFFF"
            )
            cell.fill = PatternFill("solid", fgColor=color)
    book.save(buffer)


def pdf(buffer, title, rows, stamp):
    canvas = Canvas(buffer, pagesize=A4)
    canvas.setTitle(title)
    canvas.setFillColorRGB(0.06, 0.15, 0.23)
    canvas.rect(0, 690, 596, 152, fill=1, stroke=0)
    canvas.setFillColorRGB(0.35, 0.92, 0.75)
    canvas.setFont("Helvetica-Bold", 11)
    canvas.drawString(36, 803, "PLANTPULSE    /    OPERATIONS")
    canvas.setFillColorRGB(1, 1, 1)
    canvas.setFont("Helvetica-Bold", 21)
    canvas.drawString(36, 756, title)
    canvas.setFont("Helvetica", 10)
    canvas.drawString(36, 722, stamp)
    canvas.setFillColorRGB(0.07, 0.2, 0.3)
    canvas.setFont("Helvetica-Bold", 13)
    canvas.drawString(
        36,
        648,
        f"{sum(r[2] for r in rows):,} readings     /     {sum(r[-1] for r in rows):,} threshold breaches",
    )
    for index, row in enumerate([HEADERS, *rows]):
        y = 600 - index * 35
        if index % 2 == 0:
            canvas.setFillColorRGB(0.9, 0.96, 0.96)
            canvas.rect(32, y - 11, 531, 34, fill=1, stroke=0)
        canvas.setFillColorRGB(0.07, 0.2, 0.3)
        canvas.setFont("Helvetica-Bold" if index == 0 else "Helvetica", 9)
        canvas.drawString(40, y, str(row[0]))
        for x, value in zip([155, 232, 310, 393, 474, 554], row[1:], strict=True):
            canvas.drawRightString(x, y, str(value))
    canvas.setFont("Helvetica", 10)
    canvas.drawString(
        36,
        100,
        "Calendar day in India (UTC+05:30). Values are grouped by metric across sensors.",
    )
    canvas.drawString(
        36,
        82,
        "Simulated limits for demonstration only. Today's totals are provisional.",
    )
    canvas.save()


def download(day, stats, kind):
    output = BytesIO()
    title = f"Daily operations   /   {day.isoformat()}"
    stamp = datetime.now(IST).strftime(
        "PlantPulse   |   Generated %d %b %Y at %H:%M:%S IST"
    )
    rows = [
        [
            key.replace("_", " ").title(),
            s["unit"],
            s["count"],
            s["min"],
            s["avg"],
            s["max"],
            s["alerts"],
        ]
        for key, s in sorted(stats.items())
    ]
    (pdf if kind == "pdf" else excel)(output, title, rows, stamp)
    output.seek(0)
    return send_file(
        output, download_name=f"PlantPulse-{day}.{kind}", as_attachment=True, max_age=0
    )
