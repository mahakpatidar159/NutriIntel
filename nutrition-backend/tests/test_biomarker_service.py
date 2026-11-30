"""
Unit tests for BiomarkerService, run against a hand-written in-memory
fake of BiomarkerRepository — no database required. This is the
payoff of the repository-interface split described in ARCHITECTURE.md
§5: the service layer is testable in isolation.
"""
import uuid

import pytest

from app.domain.repositories.reference_data_repository import BiomarkerRepository
from app.services.biomarker_service import (
    BiomarkerNotFoundError,
    BiomarkerService,
    ReferenceRangeNotFoundError,
)


class _FakeBiomarker:
    def __init__(self, id_, name, unit):
        self.id = id_
        self.name = name
        self.unit = unit


class _FakeRange:
    def __init__(self, low, high, severely_low=None):
        self.low_threshold = low
        self.high_threshold = high
        self.severely_low_threshold = severely_low


class FakeBiomarkerRepository(BiomarkerRepository):
    def add(self, biomarker):  # only the Biomarker Catalog importer calls add()
        raise NotImplementedError

    def __init__(self):
        self.biomarker_id = uuid.uuid4()
        self._biomarker = _FakeBiomarker(self.biomarker_id, "Serum Ferritin", "ng/mL")
        self._range = _FakeRange(low=20, high=250, severely_low=10)

    def get_by_id(self, biomarker_id):
        return self._biomarker if biomarker_id == self.biomarker_id else None

    def get_by_name(self, name):
        return self._biomarker if name == self._biomarker.name else None

    def list_all(self):
        return [self._biomarker]

    def get_reference_range(self, biomarker_id, gender, age_years):
        return self._range if biomarker_id == self.biomarker_id else None

    def add_reference_range(self, reference_range):
        return reference_range


@pytest.fixture
def repo():
    return FakeBiomarkerRepository()


@pytest.fixture
def service(repo):
    return BiomarkerService(repo)


@pytest.mark.parametrize(
    "value,expected_status",
    [
        (5, "severely_low"),
        (18, "low"),
        (21, "borderline"),
        (100, "normal"),
        (300, "high"),
    ],
)
def test_classify_value(service, repo, value, expected_status):
    result = service.classify_value(repo.biomarker_id, value, "female", 30)
    assert result.status == expected_status
    assert result.biomarker_name == "Serum Ferritin"


def test_classify_unknown_biomarker_raises(service):
    with pytest.raises(BiomarkerNotFoundError):
        service.classify_value(uuid.uuid4(), 50, "female", 30)


def test_classify_without_reference_range_raises(service, repo):
    repo._range = None
    with pytest.raises(ReferenceRangeNotFoundError):
        service.classify_value(repo.biomarker_id, 50, "female", 30)


def test_list_biomarkers_returns_the_catalog(service, repo):
    listed = service.list_biomarkers()
    assert [(b.id, b.name, b.unit) for b in listed] == [(repo.biomarker_id, "Serum Ferritin", "ng/mL")]
