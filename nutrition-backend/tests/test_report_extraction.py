"""Lab-report upload: parser, name matching, PDF + OCR extraction, and the /extract endpoint."""
import importlib.util
import io
import uuid

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_report_extraction_service
from app.infrastructure.ingestion.report_extraction.aliases import match_biomarker, normalise_unit
from app.infrastructure.ingestion.report_extraction.parser import parse_report_text
from app.infrastructure.ingestion.report_extraction.text_extractor import (
    EmptyDocumentError, OcrUnavailableError, UnsupportedFileError, extract_text,
)
from app.main import app
from app.services.auth.dto import UserDTO
from app.services.report_extraction_service import ReportExtractionResultDTO, ReportExtractionService

CATALOG = ["Ferritin", "Hemoglobin", "Vitamin D"]


# ---------------- parser ----------------
def test_parser_reads_name_value_unit_and_reference():
    rows = parse_report_text("Haemoglobin (Hb)   9.1   g/dL   12.0 - 15.5\nSerum Ferritin 8 ng/mL 15 - 150")
    assert [(r.name, r.value, r.unit, r.reference) for r in rows] == [
        ("Haemoglobin (Hb)", 9.1, "g/dL", "12.0 - 15.5"),
        ("Serum Ferritin", 8.0, "ng/mL", "15 - 150"),
    ]


def test_parser_handles_colons_and_a_name_that_starts_with_a_number():
    rows = parse_report_text("25-OH Vitamin D (Total) : 14.2 ng/mL\nHaemoglobin: 9.1 gm/dl")
    assert (rows[0].name, rows[0].value, rows[0].unit) == ("25-OH Vitamin D (Total)", 14.2, "ng/mL")
    assert (rows[1].name, rows[1].value, rows[1].unit) == ("Haemoglobin", 9.1, "gm/dl")


def test_parser_splits_ocr_glued_label_and_number_and_never_takes_the_reference_range_as_the_value():
    rows = parse_report_text("Serum Ferritin8.0  ng/mL 15 -150\nTotal Leucocyte Count7200 /cumm 4000 - 11000")
    assert [(r.name, r.value, r.unit) for r in rows] == [
        ("Serum Ferritin", 8.0, "ng/mL"), ("Total Leucocyte Count", 7200.0, "/cumm"),
    ]


def test_parser_does_not_split_names_that_legitimately_contain_digits():
    rows = parse_report_text("Vitamin B12 210 pg/mL 200 - 900\nHbA1c 6.1 % 4.0 - 5.6")
    assert [(r.name, r.value) for r in rows] == [("Vitamin B12", 210.0), ("HbA1c", 6.1)]


@pytest.mark.parametrize("line", [
    "Patient Name: Demo Patient", "Age / Sex: 30 Years / Female", "Reg No: 100234 Sample Collected: 28-11-2026",
    "Report Date: 28-11-2026 Page 1 of 1", "Phone 9876543210", "Test Name Result Unit Reference Range", "ab 5",
])
def test_parser_skips_headers_dates_ids_and_noise(line):
    assert parse_report_text(line) == []


def test_parser_keeps_a_less_than_qualifier_and_dedupes():
    rows = parse_report_text("CRP <5 mg/L\nCRP <5 mg/L")
    assert len(rows) == 1 and rows[0].qualifier == "<" and rows[0].value == 5.0


# ---------------- matching ----------------
@pytest.mark.parametrize("printed,expected", [
    ("Haemoglobin (Hb)", "Hemoglobin"), ("HB", "Hemoglobin"), ("Serum Ferritin", "Ferritin"),
    ("25-OH Vitamin D (Total)", "Vitamin D"), ("25 Hydroxy Vitamin D, Total", "Vitamin D"),
    ("Vitamin D3", "Vitamin D"), ("Ferritin", "Ferritin"),
])
def test_names_on_reports_map_to_catalog_biomarkers(printed, expected):
    assert match_biomarker(printed, CATALOG) == expected


@pytest.mark.parametrize("printed", ["Vitamin B12", "Total Leucocyte Count", "Blood Glucose Fasting", "Platelet Count", ""])
def test_unknown_tests_are_not_force_matched(printed):
    assert match_biomarker(printed, CATALOG) is None


def test_an_alias_for_a_biomarker_missing_from_the_catalog_is_never_suggested():
    assert match_biomarker("Haemoglobin", ["Ferritin"]) is None


@pytest.mark.parametrize("raw,expected", [("gm/dl", "g/dL"), ("NG/ML", "ng/mL"), ("g/dl", "g/dL"), (None, None), ("furlongs", "furlongs")])
def test_unit_normalisation(raw, expected):
    assert normalise_unit(raw) == expected


# ---------------- file reading ----------------
def _sample_pdf_bytes():
    pytest.importorskip("reportlab")
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 780
    for line in ("DEMO LAB - SYNTHETIC SAMPLE", "Patient Name: Demo Patient", "Test Name Result Unit Reference Range",
                 "Haemoglobin (Hb) 9.1 g/dL 12.0 - 15.5", "Serum Ferritin 8.0 ng/mL 15 - 150",
                 "25-OH Vitamin D (Total) 14.2 ng/mL 30 - 100", "Vitamin B12 210 pg/mL 200 - 900"):
        c.drawString(50, y, line); y -= 18
    c.save()
    return buf.getvalue()


class _Repo:
    class _B:
        def __init__(self, n, u): self.name, self.unit = n, u

    def list_all(self):
        return [self._B("Ferritin", "ng/mL"), self._B("Hemoglobin", "g/dL"), self._B("Vitamin D", "ng/mL")]


def test_digital_pdf_is_read_from_its_text_layer_and_matched():
    result = ReportExtractionService(_Repo()).extract(_sample_pdf_bytes(), "report.pdf")
    assert result.method == "pdf_text"
    by_name = {e.raw_biomarker_name: e for e in result.entries}
    assert by_name["Haemoglobin (Hb)"].suggested_biomarker == "Hemoglobin" and by_name["Haemoglobin (Hb)"].value == 9.1
    assert by_name["Serum Ferritin"].suggested_biomarker == "Ferritin"
    assert by_name["Vitamin B12"].suggested_biomarker is None
    assert result.recognised_count == 3
    assert [e.suggested_biomarker is not None for e in result.entries][:3] == [True, True, True]   # recognised first


def test_a_unit_that_differs_from_the_catalog_is_flagged():
    svc = ReportExtractionService(_Repo())
    from app.infrastructure.ingestion.report_extraction import text_extractor as te
    original = te.extract_text
    import app.services.report_extraction_service as mod
    mod.extract_text = lambda c, f: te.ExtractedText(text="Serum Ferritin 8 ng/dL", method="pdf_text", pages=1)
    try:
        entry = svc.extract(b"x", "a.pdf").entries[0]
    finally:
        mod.extract_text = original
    assert entry.unit_mismatch and entry.expected_unit == "ng/mL"


@pytest.mark.parametrize("content,name", [
    (b"", "empty.pdf"), (b"not a pdf at all", "fake.pdf"), (b"MZ\x90\x00 executable", "virus.png"),
    (b"<html><script>alert(1)</script>", "page.jpg"),
])
def test_files_that_are_not_really_pdf_or_image_are_rejected_by_content_not_name(content, name):
    with pytest.raises((UnsupportedFileError, EmptyDocumentError)):
        extract_text(content, name)


def test_oversized_upload_is_rejected():
    with pytest.raises(UnsupportedFileError, match="larger"):
        extract_text(b"%PDF-" + b"0" * (10 * 1024 * 1024 + 1), "big.pdf")


@pytest.mark.skipif(importlib.util.find_spec("rapidocr_onnxruntime") is None, reason="OCR package not installed")
def test_a_photo_of_a_report_is_read_with_ocr():
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (900, 320), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 30)
    except OSError:
        pytest.skip("no TrueType font available to render the test image")
    draw.text((30, 40), "Haemoglobin (Hb)   9.1   g/dL   12.0 - 15.5", fill="black", font=font)
    draw.text((30, 120), "Serum Ferritin   8.0   ng/mL   15 - 150", fill="black", font=font)
    buf = io.BytesIO(); img.save(buf, "PNG")
    result = ReportExtractionService(_Repo()).extract(buf.getvalue(), "photo.png")
    assert result.method == "ocr_image"
    assert {e.suggested_biomarker for e in result.entries} >= {"Hemoglobin", "Ferritin"}
    assert any("OCR" in n for n in result.notes)


# ---------------- endpoint ----------------
ME = UserDTO(id=uuid.uuid4(), email="me@example.com", display_name="Me", is_active=True, is_admin=False)


class _FakeService:
    def __init__(self, error=None):
        self.error, self.calls = error, []

    def extract(self, content, filename):
        self.calls.append((len(content), filename))
        if self.error:
            raise self.error
        return ReportExtractionResultDTO(method="pdf_text", pages=1, entries=[], recognised_count=0, notes=[])


@pytest.fixture
def api():
    app.dependency_overrides.clear()
    yield TestClient(app)
    app.dependency_overrides.clear()


def _authed(error=None):
    service = _FakeService(error)
    app.dependency_overrides[get_current_user] = lambda: ME
    app.dependency_overrides[get_report_extraction_service] = lambda: service
    return service


def _upload(client, data=b"%PDF-1.4 x", name="r.pdf"):
    return client.post("/api/v1/blood-reports/extract", files={"file": (name, data, "application/pdf")})


def test_extract_requires_a_login(api):
    assert _upload(api).status_code in (401, 403)


def test_extract_returns_candidates_for_a_logged_in_user(api):
    service = _authed()
    response = _upload(api)
    assert response.status_code == 200 and response.json()["method"] == "pdf_text"
    assert service.calls == [(len(b"%PDF-1.4 x"), "r.pdf")]


@pytest.mark.parametrize("error,status", [
    (UnsupportedFileError("bad type"), 415), (OcrUnavailableError("install ocr"), 501), (EmptyDocumentError("nothing"), 422),
])
def test_extract_maps_failures_to_clear_http_errors(api, error, status):
    _authed(error)
    response = _upload(api)
    assert response.status_code == status and response.json()["detail"]


def test_extract_rejects_oversized_uploads_before_processing(api):
    service = _authed()
    response = _upload(api, data=b"%PDF-" + b"0" * (10 * 1024 * 1024 + 10))
    assert response.status_code == 413 and service.calls == []
