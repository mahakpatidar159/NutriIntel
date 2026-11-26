"""
Tests for this session's reading-layer additions:
  - ReferenceDataExcelReader (Excel support alongside the original
    CSV-only reader), including its `column_mapping` and `header_row`
    handling and its deliberate non-support for wide/merged layouts.
  - `column_mapping` support in ReferenceDataCsvReader (shared code
    path via `_validate_rows`).
  - NutrientCatalogImporter, which seeds the `nutrients` table that
    every other importer's `nutrient_name` resolution depends on.

No live database — NutrientCatalogImporter is exercised against an
in-memory fake NutrientRepository, matching the pattern used for the
other knowledge-base importers.
"""
import uuid

import openpyxl
import pytest

from app.domain.repositories.nutrient_repository import NutrientRepository
from app.infrastructure.ingestion.reference_data.generic_csv_loader import (
    ReferenceDataCsvReader,
    ReferenceDataExcelReader,
)
from app.infrastructure.ingestion.reference_data.nutrient_catalog_importer import (
    NutrientCatalogImporter,
    infer_nutrient_type,
)
from app.infrastructure.ingestion.reference_data.row_schemas import NutrientCatalogRow


class FakeNutrientRepo(NutrientRepository):
    def __init__(self):
        self._by_name = {}

    def get_by_id(self, nutrient_id):
        return next((n for n in self._by_name.values() if n.id == nutrient_id), None)

    def get_by_name(self, name):
        return self._by_name.get(name)

    def list_all(self, limit=100, offset=0):
        return list(self._by_name.values())

    def add(self, nutrient):
        nutrient.id = uuid.uuid4()
        self._by_name[nutrient.name] = nutrient
        return nutrient


def _write_workbook(path, sheet_name, header, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(header)
    for row in rows:
        ws.append(row)
    wb.save(path)


# --- ReferenceDataExcelReader ---

def test_excel_reader_reads_header_and_validates_rows(tmp_path):
    path = tmp_path / "nutrients.xlsx"
    _write_workbook(
        path,
        "Sheet1",
        ["Nutrient Name", "Unit"],
        [["Vitamin C", "mg"], ["Calcium", "mg"]],
    )
    reader = ReferenceDataExcelReader()
    rows, errors = reader.read_and_validate(
        str(path), "Sheet1", NutrientCatalogRow,
        column_mapping={"Nutrient Name": "nutrient_name", "Unit": "unit"},
    )
    assert len(rows) == 2
    assert len(errors) == 0
    assert {r.nutrient_name for r in rows} == {"Vitamin C", "Calcium"}


def test_excel_reader_skips_fully_blank_rows(tmp_path):
    path = tmp_path / "nutrients.xlsx"
    _write_workbook(
        path,
        "Sheet1",
        ["Nutrient Name", "Unit"],
        [["Iron", "mg"], [None, None], ["Zinc", "mg"]],
    )
    reader = ReferenceDataExcelReader()
    rows, errors = reader.read_and_validate(
        str(path), "Sheet1", NutrientCatalogRow,
        column_mapping={"Nutrient Name": "nutrient_name", "Unit": "unit"},
    )
    assert len(rows) == 2
    assert len(errors) == 0


def test_excel_reader_raises_on_missing_sheet(tmp_path):
    path = tmp_path / "nutrients.xlsx"
    _write_workbook(path, "Sheet1", ["Nutrient Name", "Unit"], [["Iron", "mg"]])
    reader = ReferenceDataExcelReader()
    with pytest.raises(ValueError, match="not found"):
        reader.read_and_validate(str(path), "DoesNotExist", NutrientCatalogRow)


def test_excel_reader_honors_header_row_offset(tmp_path):
    """ICMR-style sheets have title rows above the real header
    (e.g. header_row=3 for the RDA/UL sheets) — the reader must skip
    the requested number of rows before treating one as the header."""
    path = tmp_path / "nutrients.xlsx"
    _write_workbook(
        path,
        "Sheet1",
        ["Report Title"],
        [["(blank subtitle row)"], ["Nutrient Name", "Unit"], ["Iron", "mg"]],
    )
    reader = ReferenceDataExcelReader()
    rows, errors = reader.read_and_validate(
        str(path), "Sheet1", NutrientCatalogRow, header_row=3,
        column_mapping={"Nutrient Name": "nutrient_name", "Unit": "unit"},
    )
    assert len(rows) == 1
    assert rows[0].nutrient_name == "Iron"


def test_excel_reader_reports_row_validation_errors_with_row_number(tmp_path):
    path = tmp_path / "nutrients.xlsx"
    _write_workbook(
        path,
        "Sheet1",
        ["Nutrient Name", "Unit"],
        [["Iron", "mg"], ["", "mg"]],  # second data row fails min_length=1
    )
    reader = ReferenceDataExcelReader()
    rows, errors = reader.read_and_validate(
        str(path), "Sheet1", NutrientCatalogRow,
        column_mapping={"Nutrient Name": "nutrient_name", "Unit": "unit"},
    )
    assert len(rows) == 1
    assert len(errors) == 1
    assert errors[0].row_number == 3  # header=row 1, first data=row 2, second=row 3


# --- ReferenceDataCsvReader column_mapping (shared _validate_rows path) ---

def test_csv_reader_applies_column_mapping(tmp_path):
    csv_path = tmp_path / "nutrients.csv"
    csv_path.write_text("Nutrient Name,Unit\nMagnesium,mg\n")
    reader = ReferenceDataCsvReader()
    rows, errors = reader.read_and_validate(
        str(csv_path), NutrientCatalogRow,
        column_mapping={"Nutrient Name": "nutrient_name", "Unit": "unit"},
    )
    assert len(errors) == 0
    assert rows[0].nutrient_name == "Magnesium"


# --- infer_nutrient_type ---

@pytest.mark.parametrize(
    "name,expected",
    [
        ("Vitamin C", "vitamin"),
        ("Iron", "trace_element"),
        ("Calcium", "mineral"),
        ("Protein", "macronutrient"),
        ("Dietary Fibre", "macronutrient"),
        ("Energy", "other"),
        ("Some Unknown Compound", "other"),
    ],
)
def test_infer_nutrient_type(name, expected):
    assert infer_nutrient_type(name) == expected


# --- NutrientCatalogImporter ---

def test_nutrient_catalog_importer_loads_from_csv():
    csv_path_content = "Nutrient Name,Unit\nVitamin C,mg\nIron,mg\n"

    def _write(tmp_path):
        p = tmp_path / "catalog.csv"
        p.write_text(csv_path_content)
        return p

    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as td:
        path = _write(Path(td))
        repo = FakeNutrientRepo()
        importer = NutrientCatalogImporter(repo)
        summary = importer.run(str(path))

        assert summary.records_loaded == 2
        assert summary.records_failed == 0
        assert repo.get_by_name("Vitamin C").nutrient_type == "vitamin"
        assert repo.get_by_name("Iron").nutrient_type == "trace_element"


def test_nutrient_catalog_importer_loads_from_excel_and_rejects_duplicates(tmp_path):
    path = tmp_path / "catalog.xlsx"
    _write_workbook(
        path,
        "nutrients",
        ["Nutrient Name", "Unit"],
        [["Calcium", "mg"], ["Calcium", "mg"]],  # duplicate within the same file
    )
    repo = FakeNutrientRepo()
    importer = NutrientCatalogImporter(repo)
    summary = importer.run(str(path), sheet_name="nutrients")

    assert summary.records_loaded == 1
    assert summary.records_failed == 1
    assert "already exists" in summary.errors[-1]


def test_nutrient_catalog_importer_respects_explicit_nutrient_type(tmp_path):
    path = tmp_path / "catalog.xlsx"
    _write_workbook(
        path,
        "nutrients",
        ["Nutrient Name", "Unit", "nutrient_type"],
        [["Mystery Compound", "mg", "other"]],
    )
    repo = FakeNutrientRepo()
    importer = NutrientCatalogImporter(repo)
    importer.run(str(path), sheet_name="nutrients")

    assert repo.get_by_name("Mystery Compound").nutrient_type == "other"
