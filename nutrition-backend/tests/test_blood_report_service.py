"""
Tests for Phase 2: Blood Report Processing (BloodReportProcessingService).

In-memory fakes throughout — no live database, consistent with every
other test module in this project (see HANDOFF.md §8).
"""
import uuid
from datetime import date

import pytest

from app.domain.repositories.biomarker_nutrient_mapping_repository import (
    BiomarkerNutrientMappingRepository,
)
from app.domain.repositories.blood_report_repository import BloodReportRepository
from app.domain.repositories.reference_data_repository import BiomarkerRepository
from app.services.biomarker_service import BiomarkerService
from app.services.blood_report_dto import RawBiomarkerEntryDTO
from app.services.blood_report_service import BloodReportProcessingService
from app.services.nutrition_intelligence.biomarker_interpreter import BiomarkerInterpreter
from app.services.nutrition_intelligence.nutrient_signal_mapper import NutrientSignalMapper


class _Biomarker:
    def __init__(self, id_, name, unit):
        self.id = id_
        self.name = name
        self.unit = unit


class _ReferenceRange:
    def __init__(self, low, high, severely_low=None):
        self.low_threshold = low
        self.high_threshold = high
        self.severely_low_threshold = severely_low


class FakeBiomarkerRepo(BiomarkerRepository):
    def add(self, biomarker):  # only the Biomarker Catalog importer calls add()
        raise NotImplementedError

    def __init__(self, biomarkers, ranges=None):
        self._by_name = {b.name: b for b in biomarkers}
        self._by_id = {b.id: b for b in biomarkers}
        self._ranges = ranges or {}  # biomarker_id -> ReferenceRange

    def get_by_id(self, biomarker_id):
        return self._by_id.get(biomarker_id)

    def get_by_name(self, name):
        return self._by_name.get(name)

    def list_all(self):
        return list(self._by_name.values())

    def get_reference_range(self, biomarker_id, gender, age_years):
        return self._ranges.get(biomarker_id)

    def add_reference_range(self, reference_range):
        self._ranges[reference_range.biomarker_id] = reference_range
        return reference_range


class FakeBloodReportRepo(BloodReportRepository):
    def __init__(self):
        self._by_id = {}

    def get_by_id(self, report_id):
        return self._by_id.get(report_id)

    def list_for_user(self, user_id, limit=20, offset=0):
        return [r for r in self._by_id.values() if r.user_id == user_id]

    def add(self, report):
        report.id = uuid.uuid4()
        for e in report.entries:
            e.id = uuid.uuid4()
        self._by_id[report.id] = report
        return report


class FakeMappingRepo(BiomarkerNutrientMappingRepository):
    def get_nutrients_for_biomarker(self, biomarker_id):
        return []

    def get_biomarkers_for_nutrient(self, nutrient_id):
        return []

    def add(self, mapping):
        return mapping


def _make_service(biomarkers, ranges=None):
    biomarker_repo = FakeBiomarkerRepo(biomarkers, ranges)
    blood_report_repo = FakeBloodReportRepo()
    interpreter = BiomarkerInterpreter(BiomarkerService(biomarker_repo))
    signal_mapper = NutrientSignalMapper(FakeMappingRepo())
    return BloodReportProcessingService(biomarker_repo, blood_report_repo, interpreter, signal_mapper), blood_report_repo


def test_process_report_resolves_known_biomarker_and_classifies_it():
    iron_id = uuid.uuid4()
    ferritin = _Biomarker(iron_id, "Ferritin", "ng/mL")
    ranges = {iron_id: _ReferenceRange(low=20, high=200)}
    service, repo = _make_service([ferritin], ranges)

    result = service.process_report(
        user_id=uuid.uuid4(), gender="female", age_years=30, report_date=date(2026, 7, 1),
        entries=[RawBiomarkerEntryDTO(raw_biomarker_name="Ferritin", value=10, unit="ng/mL")],
    )

    assert len(result.entries) == 1
    assert result.entries[0].status == "resolved"
    assert result.entries[0].biomarker_id == iron_id
    assert len(result.classifications) == 1
    assert result.classifications[0].status == "low"


def test_process_report_resolves_biomarker_name_case_insensitively():
    b12_id = uuid.uuid4()
    b12 = _Biomarker(b12_id, "Vitamin B12", "pg/mL")
    ranges = {b12_id: _ReferenceRange(low=200, high=900)}
    service, repo = _make_service([b12], ranges)

    result = service.process_report(
        user_id=uuid.uuid4(), gender="male", age_years=40, report_date=date(2026, 7, 1),
        entries=[RawBiomarkerEntryDTO(raw_biomarker_name="vitamin b12", value=500, unit="pg/mL")],
    )
    assert result.entries[0].status == "resolved"
    assert result.entries[0].biomarker_id == b12_id


def test_process_report_reports_unresolved_name_without_failing_the_whole_report():
    service, repo = _make_service([])

    result = service.process_report(
        user_id=uuid.uuid4(), gender="male", age_years=40, report_date=date(2026, 7, 1),
        entries=[RawBiomarkerEntryDTO(raw_biomarker_name="Made Up Marker", value=5, unit="mg/dL")],
    )
    assert result.entries[0].status == "unresolved_name"
    assert "Made Up Marker" in result.entries[0].error_message
    assert result.classifications == []
    assert result.nutrient_signals == []


def test_process_report_flags_unit_mismatch_without_converting():
    hba1c_id = uuid.uuid4()
    hba1c = _Biomarker(hba1c_id, "HbA1c", "%")
    service, repo = _make_service([hba1c], {hba1c_id: _ReferenceRange(low=4, high=5.6)})

    result = service.process_report(
        user_id=uuid.uuid4(), gender="male", age_years=40, report_date=date(2026, 7, 1),
        entries=[RawBiomarkerEntryDTO(raw_biomarker_name="HbA1c", value=42, unit="mmol/mol")],
    )
    assert result.entries[0].status == "unit_mismatch"
    assert result.entries[0].biomarker_id == hba1c_id  # name still resolved
    assert "no automatic conversion" in result.entries[0].error_message
    assert result.classifications == []  # not classified — never guess the conversion


def test_process_report_flags_negative_value_as_invalid_without_looking_up_biomarker():
    service, repo = _make_service([_Biomarker(uuid.uuid4(), "Iron", "mcg/dL")])

    result = service.process_report(
        user_id=uuid.uuid4(), gender="male", age_years=40, report_date=date(2026, 7, 1),
        entries=[RawBiomarkerEntryDTO(raw_biomarker_name="Iron", value=-5, unit="mcg/dL")],
    )
    assert result.entries[0].status == "invalid_value"
    assert result.entries[0].biomarker_id is None


def test_process_report_persists_all_entries_including_failed_ones():
    known_id = uuid.uuid4()
    known = _Biomarker(known_id, "Ferritin", "ng/mL")
    service, repo = _make_service([known], {known_id: _ReferenceRange(low=20, high=200)})

    result = service.process_report(
        user_id=uuid.uuid4(), gender="female", age_years=30, report_date=date(2026, 7, 1),
        entries=[
            RawBiomarkerEntryDTO(raw_biomarker_name="Ferritin", value=50, unit="ng/mL"),
            RawBiomarkerEntryDTO(raw_biomarker_name="Unknown Thing", value=1, unit=None),
        ],
    )
    saved = repo.get_by_id(result.blood_report_id)
    assert saved is not None
    assert len(saved.entries) == 2
    statuses = {e.status for e in saved.entries}
    assert statuses == {"resolved", "unresolved_name"}


def test_process_report_accepts_entry_with_no_unit_supplied():
    ferritin_id = uuid.uuid4()
    ferritin = _Biomarker(ferritin_id, "Ferritin", "ng/mL")
    service, repo = _make_service([ferritin], {ferritin_id: _ReferenceRange(low=20, high=200)})

    result = service.process_report(
        user_id=uuid.uuid4(), gender="female", age_years=30, report_date=date(2026, 7, 1),
        entries=[RawBiomarkerEntryDTO(raw_biomarker_name="Ferritin", value=50, unit=None)],
    )
    assert result.entries[0].status == "resolved"


def test_get_report_recomputes_classification_on_demand_and_is_not_persisted():
    ferritin_id = uuid.uuid4()
    ferritin = _Biomarker(ferritin_id, "Ferritin", "ng/mL")
    service, repo = _make_service([ferritin], {ferritin_id: _ReferenceRange(low=20, high=200)})
    owner = uuid.uuid4()

    submitted = service.process_report(
        user_id=owner, gender="female", age_years=30, report_date=date(2026, 7, 1),
        entries=[RawBiomarkerEntryDTO(raw_biomarker_name="Ferritin", value=10, unit="ng/mL")],
    )

    fetched = service.get_report(submitted.blood_report_id, owner, gender="female", age_years=30)
    assert fetched.classifications[0].status == "low"
    assert fetched.entries[0].raw_value == 10


def test_get_report_returns_none_for_unknown_id():
    service, repo = _make_service([])
    assert service.get_report(uuid.uuid4(), uuid.uuid4(), gender="male", age_years=30) is None


# --- ownership, history and stored demographics (added with the auth fix) ---

def _submit(service, owner, value=10):
    return service.process_report(
        user_id=owner, gender="female", age_years=30, report_date=date(2026, 7, 1),
        entries=[RawBiomarkerEntryDTO(raw_biomarker_name="Ferritin", value=value, unit="ng/mL")],
    )


def _ferritin_service():
    ferritin_id = uuid.uuid4()
    return _make_service([_Biomarker(ferritin_id, "Ferritin", "ng/mL")],
                         {ferritin_id: _ReferenceRange(low=20, high=200)})


def test_a_user_cannot_read_another_users_report():
    service, _ = _ferritin_service()
    alice, mallory = uuid.uuid4(), uuid.uuid4()
    report = _submit(service, alice)

    assert service.get_report(report.blood_report_id, alice) is not None
    # indistinguishable from "does not exist" so IDs can't be probed
    assert service.get_report(report.blood_report_id, mallory) is None


def test_list_reports_returns_only_the_callers_reports_with_counts():
    service, _ = _ferritin_service()
    alice, bob = uuid.uuid4(), uuid.uuid4()
    _submit(service, alice)
    _submit(service, alice)
    _submit(service, bob)

    mine = service.list_reports(alice)
    assert len(mine) == 2
    assert all(r.entry_count == 1 and r.resolved_count == 1 for r in mine)
    assert len(service.list_reports(bob)) == 1
    assert service.list_reports(uuid.uuid4()) == []


def test_get_report_uses_stored_demographics_when_none_supplied():
    service, _ = _ferritin_service()
    owner = uuid.uuid4()
    report = _submit(service, owner)
    fetched = service.get_report(report.blood_report_id, owner)  # no gender/age given
    assert fetched.classifications[0].status == "low"
    assert service.list_reports(owner)[0].gender == "female"
    assert service.list_reports(owner)[0].age_years == 30


def test_get_report_without_stored_demographics_requires_them():
    service, repo = _ferritin_service()
    owner = uuid.uuid4()
    report = _submit(service, owner)
    stored = repo._by_id[report.blood_report_id]
    stored.gender, stored.age_years = None, None  # a pre-migration-0008 report

    with pytest.raises(ValueError, match="no stored gender/age"):
        service.get_report(report.blood_report_id, owner)
    assert service.get_report(report.blood_report_id, owner, "female", 30) is not None
