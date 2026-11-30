#!/usr/bin/env python3
"""Builds a SYNTHETIC lab report (PDF + a 'photo' PNG of it) for demos and tests.

Every value is made up to exercise the extractor: it is NOT real patient data and the numbers
are not medical advice. Output: sample_data/sample_lab_report.pdf and sample_lab_report_photo.png
(requires: pip install reportlab pdfplumber pillow).
"""
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parent.parent / "sample_data"

ROWS = [
    ("HAEMATOLOGY", None, None, None),
    ("Haemoglobin (Hb)", "9.1", "g/dL", "12.0 - 15.5"),
    ("Total Leucocyte Count", "7200", "/cumm", "4000 - 11000"),
    ("Platelet Count", "2.1", "lakhs/cumm", "1.5 - 4.5"),
    ("IRON STUDIES", None, None, None),
    ("Serum Ferritin", "8.0", "ng/mL", "15 - 150"),
    ("VITAMINS", None, None, None),
    ("25-OH Vitamin D (Total)", "14.2", "ng/mL", "30 - 100"),
    ("Vitamin B12", "210", "pg/mL", "200 - 900"),
    ("BIOCHEMISTRY", None, None, None),
    ("Blood Glucose Fasting", "92", "mg/dL", "70 - 100"),
]


def build() -> Path:
    pdf_path = OUT / "sample_lab_report.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    w, h = A4
    y = h - 60
    c.setFont("Helvetica-Bold", 15); c.drawString(50, y, "DEMO DIAGNOSTIC LABORATORY"); y -= 20
    c.setFont("Helvetica-Bold", 9)
    c.drawString(50, y, "SYNTHETIC SAMPLE REPORT - created for software demonstration. Not a real patient."); y -= 26
    c.setFont("Helvetica", 10)
    for line in ("Patient Name: Demo Patient", "Age / Sex: 30 Years / Female", "Reg No: 100234    Sample Collected: 28-11-2026",
                 "Report Date: 28-11-2026    Page 1 of 1"):
        c.drawString(50, y, line); y -= 15
    y -= 12
    c.setFont("Helvetica-Bold", 10)
    for x, label in ((50, "Test Name"), (260, "Result"), (320, "Unit"), (410, "Reference Range")):
        c.drawString(x, y, label)
    y -= 18
    for name, value, unit, ref in ROWS:
        if value is None:
            c.setFont("Helvetica-Bold", 10); c.drawString(50, y, name); y -= 18; continue
        c.setFont("Helvetica", 10)
        c.drawString(50, y, name); c.drawString(260, y, value); c.drawString(320, y, unit); c.drawString(410, y, ref)
        y -= 18
    c.save()
    return pdf_path


def build_photo(pdf_path: Path) -> Path:
    import pdfplumber

    with pdfplumber.open(pdf_path) as pdf:
        image = pdf.pages[0].to_image(resolution=130).original.convert("RGB")
    png = OUT / "sample_lab_report_photo.png"
    image.save(png)
    return png


if __name__ == "__main__":
    pdf = build()
    print("wrote", pdf, "and", build_photo(pdf))
