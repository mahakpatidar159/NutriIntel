"""
Tests for icmr_demographic_parser.py and the ICMR RDA/UL wide-format
importers (icmr_rda_ul_importer.py). Exercised against synthetic
workbooks shaped like the real ICMR-NIN sheets (title rows above the
header, one row per demographic, one column per nutrient) — not the
real proprietary file, but the same structural shape the handoff
documents (528/528, 328, 130 rows loaded against the real sheet).

Uses in-memory fake repositories, matching the established pattern
for every other knowledge-base importer test.
"""
import uuid

import openpyxl
import pytest

from app.domain.repositories.knowledge_registry_repository import (
    KnowledgeImportBatchRepository,
    KnowledgeSourceRepository,
)
from app.domain.repositories.nutrient_repository import NutrientRepository
from app.domain.repositories.reference_data_repository import RDARepository, UpperLimitRepository
from app.infrastructure.ingestion.reference_data.icmr_demographic_parser import (
    NO_UPPER_AGE_BOUND,
    parse_icmr_demographic_label,
)
from app.infrastructure.ingestion.reference_data.icmr_rda_ul_importer import (
    IcmrRdaImporter,
    IcmrUpperLimitImporter,
)


# --- parse_icmr_demographic_label ---

@pytest.mark.parametrize(
    "primary,secondary,expected",
    [
        ("Adult Men >18y", None, ("male", 18, NO_UPPER_AGE_BOUND, None)),
        ("Men", None, ("male", 18, NO_UPPER_AGE_BOUND, None)),
        ("Women", None, ("female", 18, NO_UPPER_AGE_BOUND, None)),
        ("Boys 10-12y", None, ("male", 10, 12, None)),
        ("Girls 10-12y", None, ("female", 10, 12, None)),
        ("Children 1-3y", None, ("any", 1, 3, None)),
        ("Pregnant woman (2nd Trimester)", None, ("female", 18, 50, "pregnancy_trimester_2")),
        ("Women", "Pregnant woman", ("female", 18, 50, "pregnancy")),
        ("Women", "Lactation 0-6m", ("female", 18, 50, "lactation_0_6m")),
        ("Infants", "0-6 m", ("any", 0, 1, "infant_0_6m")),
    ],
)
def test_parse_icmr_demographic_label_recognized_shapes(primary, secondary, expected):
    result = parse_icmr_demographic_label(primary, secondary)
    assert result is not None
    assert (result.gender, result.age_min_years, result.age_max_years, result.life_stage) == expected


def test_parse_icmr_demographic_label_returns_none_for_unrecognized_text():
    assert parse_icmr_demographic_label("Some Unrelated Header", None) is None


# --- Fakes ---

class _Nutrient:
    def __init__(self, id_, name):
        self.id = id_
        self.name = name


class FakeNutrientRepo(NutrientRepository):
    def __init__(self, names):
        self._by_name = {n: _Nutrient(uuid.uuid4(), n) for n in names}

    def get_by_id(self, nutrient_id):
        return next((n for n in self._by_name.values() if n.id == nutrient_id), None)

    def get_by_name(self, name):
        return self._by_name.get(name)

    def list_all(self, limit=100, offset=0):
        return list(self._by_name.values())

    def add(self, nutrient):
        return nutrient


class FakeRDARepo(RDARepository):
    def __init__(self):
        self.saved = []

    def get_for_nutrient(self, nutrient_id, gender, age_years, life_stage=None):
        return next((r for r in self.saved if r.nutrient_id == nutrient_id), None)

    def add(self, rda):
        rda.id = uuid.uuid4()
        self.saved.append(rda)
        return rda


class FakeUpperLimitRepo(UpperLimitRepository):
    def __init__(self):
        self.saved = []

    def get_for_nutrient(self, nutrient_id, gender, age_years):
        return next((r for r in self.saved if r.nutrient_id == nutrient_id), None)

    def add(self, ul):
        ul.id = uuid.uuid4()
        self.saved.append(ul)
        return ul


class FakeSourceRepo(KnowledgeSourceRepository):
    def __init__(self):
        self.sources = {}

    def get_by_id(self, source_id):
        return self.sources.get(source_id)

    def get_by_dataset_and_version(self, dataset_name, version_label):
        return None  # no registered source -> importer proceeds with a warning

    def add(self, source):
        source.id = uuid.uuid4()
        self.sources[source.id] = source
        return source


class FakeBatchRepo(KnowledgeImportBatchRepository):
    def list_recent(self, limit: int = 50):
        return list(getattr(self, "batches", []))[:limit]

    def __init__(self):
        self.batches = []

    def add(self, batch):
        batch.id = uuid.uuid4()
        self.batches.append(batch)
        return batch

    def update(self, batch):
        return batch

    def list_for_source(self, source_id):
        return [b for b in self.batches if b.knowledge_source_id == source_id]


def _write_icmr_sheet(path, sheet_name, header, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(["Report Title Row"])  # row 1: title
    ws.append([])  # row 2: blank/subtitle
    ws.append(header)  # row 3: real header (importer uses header_row=3)
    for row in rows:
        ws.append(row)
    wb.save(path)


# --- IcmrRdaImporter ---

def test_icmr_rda_importer_loads_valid_rows(tmp_path):
    path = tmp_path / "icmr.xlsx"
    _write_icmr_sheet(
        path,
        "A2. RDA Summary",
        ["Category / Age Group", "Physical Activity Level", "Protein (g/d)", "Iron (mg/d)"],
        [
            ["Adult Men >18y", "sedentary", "54", "19"],
            ["Adult Men >18y", "heavy", "70", "19"],
        ],
    )
    nutrient_repo = FakeNutrientRepo(["Protein", "Iron"])
    rda_repo = FakeRDARepo()
    source_repo = FakeSourceRepo()
    batch_repo = FakeBatchRepo()

    importer = IcmrRdaImporter(nutrient_repo, rda_repo, source_repo, batch_repo)
    summary = importer.run(str(path))

    assert summary.records_loaded == 4  # 2 rows x 2 nutrient columns
    assert summary.records_failed == 0
    activity_levels = {r.activity_level for r in rda_repo.saved}
    assert activity_levels == {"sedentary", "heavy"}
    assert all(r.gender == "male" and r.age_min_years == 18 for r in rda_repo.saved)


def test_icmr_rda_importer_reports_unparseable_demographic(tmp_path):
    path = tmp_path / "icmr.xlsx"
    _write_icmr_sheet(
        path,
        "A2. RDA Summary",
        ["Category / Age Group", "Physical Activity Level", "Protein (g/d)"],
        [["Not A Real Demographic", "sedentary", "54"]],
    )
    nutrient_repo = FakeNutrientRepo(["Protein"])
    importer = IcmrRdaImporter(nutrient_repo, FakeRDARepo(), FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))

    assert summary.records_loaded == 0
    assert any("could not parse demographic" in e for e in summary.errors)


def test_icmr_rda_importer_reports_unknown_nutrient_column(tmp_path):
    path = tmp_path / "icmr.xlsx"
    _write_icmr_sheet(
        path,
        "A2. RDA Summary",
        ["Category / Age Group", "Physical Activity Level", "Protein (g/d)"],
        [["Adult Men >18y", "sedentary", "54"]],
    )
    # Nutrient Catalog wasn't seeded with "Protein" -> must be reported, not skipped silently
    importer = IcmrRdaImporter(FakeNutrientRepo([]), FakeRDARepo(), FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))

    assert summary.records_loaded == 0
    assert summary.records_failed == 1
    assert any("unknown nutrient 'Protein'" in e for e in summary.errors)


def test_icmr_rda_importer_reports_non_numeric_value(tmp_path):
    path = tmp_path / "icmr.xlsx"
    _write_icmr_sheet(
        path,
        "A2. RDA Summary",
        ["Category / Age Group", "Physical Activity Level", "Protein (g/d)"],
        [["Adult Men >18y", "sedentary", "not-a-number"]],
    )
    importer = IcmrRdaImporter(FakeNutrientRepo(["Protein"]), FakeRDARepo(), FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))

    assert summary.records_loaded == 0
    assert any("non-numeric value" in e for e in summary.errors)


# --- IcmrUpperLimitImporter ---

def test_icmr_upper_limit_importer_dedupes_activity_independent_rows(tmp_path):
    """UL doesn't vary by activity level — ICMR repeats the same row
    for Sedentary/Moderate/Heavy; only the first occurrence per
    demographic should be imported."""
    path = tmp_path / "icmr.xlsx"
    _write_icmr_sheet(
        path,
        "A6. Tolerable Upper Limits",
        ["Age Group", "Category of Work", "Calcium (mg/d)"],
        [
            ["Men", "sedentary", "2000"],
            ["Men", "moderate", "2000"],
            ["Men", "heavy", "2000"],
        ],
    )
    nutrient_repo = FakeNutrientRepo(["Calcium"])
    ul_repo = FakeUpperLimitRepo()
    importer = IcmrUpperLimitImporter(nutrient_repo, ul_repo, FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))

    assert summary.records_loaded == 1
    assert len(ul_repo.saved) == 1


def test_icmr_upper_limit_importer_keeps_distinct_demographics(tmp_path):
    path = tmp_path / "icmr.xlsx"
    _write_icmr_sheet(
        path,
        "A6. Tolerable Upper Limits",
        ["Age Group", "Category of Work", "Calcium (mg/d)"],
        [
            ["Men", "sedentary", "2000"],
            ["Women", "sedentary", "2000"],
        ],
    )
    nutrient_repo = FakeNutrientRepo(["Calcium"])
    ul_repo = FakeUpperLimitRepo()
    importer = IcmrUpperLimitImporter(nutrient_repo, ul_repo, FakeSourceRepo(), FakeBatchRepo())
    summary = importer.run(str(path))

    assert summary.records_loaded == 2
    assert {r.gender for r in ul_repo.saved} == {"male", "female"}


def test_icmr_importers_raise_on_missing_sheet(tmp_path):
    path = tmp_path / "icmr.xlsx"
    _write_icmr_sheet(path, "A2. RDA Summary", ["Category / Age Group", "Protein (g/d)"], [])
    importer = IcmrRdaImporter(FakeNutrientRepo(["Protein"]), FakeRDARepo(), FakeSourceRepo(), FakeBatchRepo())
    with pytest.raises(ValueError, match="not found"):
        importer.run(str(path), sheet_name="Does Not Exist")
