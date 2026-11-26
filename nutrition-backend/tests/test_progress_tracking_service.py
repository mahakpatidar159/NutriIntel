"""
Tests for Phase 6: Progress Tracking (services/progress_tracking/service.py).

In-memory fakes throughout — no live database, consistent with every
other test module in this project (see HANDOFF.md §8).

STATIC VERIFICATION ONLY — never executed in this sandbox (no
pydantic/sqlalchemy/fastapi/pytest installed, no network — see
HANDOFF.md §8). Verified via py_compile, the AST-based undefined-name
and ABC-completeness scripts, and by hand-tracing every deviation/
trend-direction example below against `ProgressTrackingService`'s
actual arithmetic before writing the assertion.
"""
import uuid
from datetime import date

import pytest

from app.domain.repositories.progress_record_repository import ProgressRecordRepository
from app.domain.repositories.reference_data_repository import BiomarkerRepository
from app.infrastructure.db.models.future import ProgressRecord
from app.services.biomarker_service import BiomarkerNotFoundError, BiomarkerService
from app.services.progress_tracking.service import (
    InvalidProgressValueError,
    ProgressTrackingService,
)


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
        self._by_id = {b.id: b for b in biomarkers}
        self._ranges = ranges or {}  # biomarker_id -> ReferenceRange

    def get_by_id(self, biomarker_id):
        return self._by_id.get(biomarker_id)

    def get_by_name(self, name):
        return next((b for b in self._by_id.values() if b.name == name), None)

    def list_all(self):
        return list(self._by_id.values())

    def get_reference_range(self, biomarker_id, gender, age_years):
        return self._ranges.get(biomarker_id)

    def add_reference_range(self, reference_range):
        self._ranges[reference_range.biomarker_id] = reference_range
        return reference_range


class FakeProgressRecordRepo(ProgressRecordRepository):
    """Mirrors SqlAlchemyProgressRecordRepository's ordering contract:
    list_for_user always returns oldest-first, optionally filtered by
    biomarker_id."""

    def __init__(self):
        self._records: list[ProgressRecord] = []

    def add(self, record):
        record.id = uuid.uuid4()
        self._records.append(record)
        return record

    def list_for_user(self, user_id, biomarker_id=None):
        matches = [r for r in self._records if r.user_id == user_id]
        if biomarker_id is not None:
            matches = [r for r in matches if r.biomarker_id == biomarker_id]
        return sorted(matches, key=lambda r: r.recorded_at)


def _make_service(biomarkers, ranges=None):
    biomarker_repo = FakeBiomarkerRepo(biomarkers, ranges)
    progress_repo = FakeProgressRecordRepo()
    service = ProgressTrackingService(
        progress_repo=progress_repo,
        biomarker_repo=biomarker_repo,
        biomarker_service=BiomarkerService(biomarker_repo),
    )
    return service, progress_repo


# --- record_value ---

def test_record_value_persists_and_returns_dto():
    ferritin_id = uuid.uuid4()
    ferritin = _Biomarker(ferritin_id, "Ferritin", "ng/mL")
    service, repo = _make_service([ferritin])
    user_id = uuid.uuid4()

    result = service.record_value(
        user_id=user_id, biomarker_id=ferritin_id, value=45.5, recorded_at=date(2026, 6, 1)
    )

    assert result.user_id == user_id
    assert result.biomarker_id == ferritin_id
    assert result.value == 45.5
    assert result.recorded_at == date(2026, 6, 1)
    assert len(repo.list_for_user(user_id)) == 1


def test_record_value_rejects_negative_value_without_looking_up_biomarker():
    service, repo = _make_service([])

    with pytest.raises(InvalidProgressValueError):
        service.record_value(
            user_id=uuid.uuid4(), biomarker_id=uuid.uuid4(), value=-1, recorded_at=date(2026, 6, 1)
        )
    assert repo.list_for_user(uuid.uuid4()) == []


def test_record_value_rejects_unknown_biomarker():
    service, repo = _make_service([])

    with pytest.raises(BiomarkerNotFoundError):
        service.record_value(
            user_id=uuid.uuid4(), biomarker_id=uuid.uuid4(), value=10, recorded_at=date(2026, 6, 1)
        )


# --- get_trends ---

def test_get_trends_returns_empty_list_when_user_has_no_records():
    service, repo = _make_service([])
    assert service.get_trends(uuid.uuid4(), gender="female", age_years=30) == []


def test_get_trends_computes_status_per_point_via_biomarker_service():
    ferritin_id = uuid.uuid4()
    ferritin = _Biomarker(ferritin_id, "Ferritin", "ng/mL")
    ranges = {ferritin_id: _ReferenceRange(low=20, high=200)}
    service, repo = _make_service([ferritin], ranges)
    user_id = uuid.uuid4()

    service.record_value(user_id, ferritin_id, 10, date(2026, 1, 1))  # low
    service.record_value(user_id, ferritin_id, 100, date(2026, 2, 1))  # normal

    trends = service.get_trends(user_id, gender="female", age_years=30)
    assert len(trends) == 1
    trend = trends[0]
    assert trend.biomarker_id == ferritin_id
    assert trend.biomarker_name == "Ferritin"
    assert trend.unit == "ng/mL"
    assert [p.status for p in trend.points] == ["low", "normal"]


def test_get_trends_reports_improving_when_deviation_shrinks():
    # low=20, high=200, span=180.
    # day 1: value=10  -> deviation = (20-10)/180 = 0.0556
    # day 2: value=15  -> deviation = (20-15)/180 = 0.0278  (smaller -> improving)
    biomarker_id = uuid.uuid4()
    biomarker = _Biomarker(biomarker_id, "Iron", "mcg/dL")
    ranges = {biomarker_id: _ReferenceRange(low=20, high=200)}
    service, repo = _make_service([biomarker], ranges)
    user_id = uuid.uuid4()

    service.record_value(user_id, biomarker_id, 10, date(2026, 1, 1))
    service.record_value(user_id, biomarker_id, 15, date(2026, 2, 1))

    trend = service.get_trends(user_id, gender="male", age_years=40)[0]
    assert trend.trend_direction == "improving"


def test_get_trends_reports_worsening_when_deviation_grows():
    # day 1: value=15 -> deviation = (20-15)/180 = 0.0278
    # day 2: value=5  -> deviation = (20-5)/180  = 0.0833  (larger -> worsening)
    biomarker_id = uuid.uuid4()
    biomarker = _Biomarker(biomarker_id, "Iron", "mcg/dL")
    ranges = {biomarker_id: _ReferenceRange(low=20, high=200)}
    service, repo = _make_service([biomarker], ranges)
    user_id = uuid.uuid4()

    service.record_value(user_id, biomarker_id, 15, date(2026, 1, 1))
    service.record_value(user_id, biomarker_id, 5, date(2026, 2, 1))

    trend = service.get_trends(user_id, gender="male", age_years=40)[0]
    assert trend.trend_direction == "worsening"


def test_get_trends_reports_stable_when_both_points_are_normal():
    # Both inside [20, 200] -> deviation 0.0 both times -> stable.
    biomarker_id = uuid.uuid4()
    biomarker = _Biomarker(biomarker_id, "Iron", "mcg/dL")
    ranges = {biomarker_id: _ReferenceRange(low=20, high=200)}
    service, repo = _make_service([biomarker], ranges)
    user_id = uuid.uuid4()

    service.record_value(user_id, biomarker_id, 50, date(2026, 1, 1))
    service.record_value(user_id, biomarker_id, 100, date(2026, 2, 1))

    trend = service.get_trends(user_id, gender="male", age_years=40)[0]
    assert trend.trend_direction == "stable"


def test_get_trends_reports_insufficient_data_for_a_single_point():
    biomarker_id = uuid.uuid4()
    biomarker = _Biomarker(biomarker_id, "Iron", "mcg/dL")
    ranges = {biomarker_id: _ReferenceRange(low=20, high=200)}
    service, repo = _make_service([biomarker], ranges)
    user_id = uuid.uuid4()

    service.record_value(user_id, biomarker_id, 50, date(2026, 1, 1))

    trend = service.get_trends(user_id, gender="male", age_years=40)[0]
    assert trend.trend_direction == "insufficient_data"
    assert len(trend.points) == 1


def test_get_trends_skips_biomarker_with_no_reference_range_on_file():
    # No demographic reference range exists at all -> BiomarkerService
    # raises ReferenceRangeNotFoundError for every point -> the whole
    # biomarker is left out of the result, never given a guessed status.
    biomarker_id = uuid.uuid4()
    biomarker = _Biomarker(biomarker_id, "Obscure Marker", "u/L")
    service, repo = _make_service([biomarker], ranges={})
    user_id = uuid.uuid4()

    service.record_value(user_id, biomarker_id, 5, date(2026, 1, 1))

    assert service.get_trends(user_id, gender="male", age_years=40) == []


def test_get_trends_groups_multiple_biomarkers_separately():
    iron_id, b12_id = uuid.uuid4(), uuid.uuid4()
    iron = _Biomarker(iron_id, "Iron", "mcg/dL")
    b12 = _Biomarker(b12_id, "Vitamin B12", "pg/mL")
    ranges = {iron_id: _ReferenceRange(low=20, high=200), b12_id: _ReferenceRange(low=200, high=900)}
    service, repo = _make_service([iron, b12], ranges)
    user_id = uuid.uuid4()

    service.record_value(user_id, iron_id, 50, date(2026, 1, 1))
    service.record_value(user_id, b12_id, 500, date(2026, 1, 1))

    trends = service.get_trends(user_id, gender="female", age_years=30)
    assert {t.biomarker_id for t in trends} == {iron_id, b12_id}


def test_get_trends_filters_by_biomarker_id_param():
    iron_id, b12_id = uuid.uuid4(), uuid.uuid4()
    iron = _Biomarker(iron_id, "Iron", "mcg/dL")
    b12 = _Biomarker(b12_id, "Vitamin B12", "pg/mL")
    ranges = {iron_id: _ReferenceRange(low=20, high=200), b12_id: _ReferenceRange(low=200, high=900)}
    service, repo = _make_service([iron, b12], ranges)
    user_id = uuid.uuid4()

    service.record_value(user_id, iron_id, 50, date(2026, 1, 1))
    service.record_value(user_id, b12_id, 500, date(2026, 1, 1))

    trends = service.get_trends(user_id, gender="female", age_years=30, biomarker_id=iron_id)
    assert len(trends) == 1
    assert trends[0].biomarker_id == iron_id


def test_get_trends_only_returns_records_for_the_requested_user():
    biomarker_id = uuid.uuid4()
    biomarker = _Biomarker(biomarker_id, "Iron", "mcg/dL")
    ranges = {biomarker_id: _ReferenceRange(low=20, high=200)}
    service, repo = _make_service([biomarker], ranges)
    user_a, user_b = uuid.uuid4(), uuid.uuid4()

    service.record_value(user_a, biomarker_id, 50, date(2026, 1, 1))
    service.record_value(user_b, biomarker_id, 60, date(2026, 1, 1))

    trends = service.get_trends(user_a, gender="female", age_years=30)
    assert len(trends) == 1
    assert trends[0].points[0].value == 50
