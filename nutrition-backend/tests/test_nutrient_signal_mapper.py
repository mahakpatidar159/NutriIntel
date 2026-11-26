"""
Verifies the many-to-many biomarker<->nutrient mapping aggregation:
multiple biomarkers pointing at the same nutrient should aggregate
into one signal, and direction resolution (low/high vs. the mapping's
declared direction) should behave correctly.
"""
import uuid

from app.domain.repositories.biomarker_nutrient_mapping_repository import (
    BiomarkerNutrientMappingRepository,
)
from app.services.dto import BiomarkerClassificationDTO
from app.services.nutrition_intelligence.nutrient_signal_mapper import NutrientSignalMapper


class _FakeNutrient:
    def __init__(self, name):
        self.name = name


class _FakeMapping:
    def __init__(self, nutrient_id, nutrient_name, direction, strength):
        self.nutrient_id = nutrient_id
        self.nutrient = _FakeNutrient(nutrient_name)
        self.direction = direction
        self.inference_strength = strength


class FakeMappingRepo(BiomarkerNutrientMappingRepository):
    def __init__(self):
        self.iron_id = uuid.uuid4()
        self.ferritin_id = uuid.uuid4()
        self.hemoglobin_id = uuid.uuid4()
        self._by_biomarker = {
            self.ferritin_id: [_FakeMapping(self.iron_id, "Iron", "low_indicates_deficiency", 0.9)],
            self.hemoglobin_id: [_FakeMapping(self.iron_id, "Iron", "low_indicates_deficiency", 0.7)],
        }

    def get_nutrients_for_biomarker(self, biomarker_id):
        return self._by_biomarker.get(biomarker_id, [])

    def add(self, mapping):
        return mapping

    def get_biomarkers_for_nutrient(self, nutrient_id):
        raise NotImplementedError


def test_multiple_biomarkers_aggregate_to_one_nutrient_signal():
    repo = FakeMappingRepo()
    mapper = NutrientSignalMapper(repo)

    classifications = [
        BiomarkerClassificationDTO(
            biomarker_id=repo.ferritin_id, biomarker_name="Ferritin", reported_value=10,
            unit="ng/mL", low_threshold=20, high_threshold=250, status="low",
        ),
        BiomarkerClassificationDTO(
            biomarker_id=repo.hemoglobin_id, biomarker_name="Hemoglobin", reported_value=9,
            unit="g/dL", low_threshold=12, high_threshold=16, status="severely_low",
        ),
    ]

    signals = mapper.map_to_nutrient_signals(classifications)

    assert len(signals) == 1
    assert signals[0].nutrient_name == "Iron"
    assert signals[0].signal == "deficiency"
    # Strength should reflect the stronger of the two contributing mappings
    assert signals[0].strength == 0.9
    assert set(signals[0].contributing_biomarkers) == {"Ferritin", "Hemoglobin"}


def test_normal_direction_mismatch_produces_no_signal():
    repo = FakeMappingRepo()
    mapper = NutrientSignalMapper(repo)

    # A HIGH reading on a biomarker mapped only as
    # "low_indicates_deficiency" should not produce a signal.
    classifications = [
        BiomarkerClassificationDTO(
            biomarker_id=repo.ferritin_id, biomarker_name="Ferritin", reported_value=500,
            unit="ng/mL", low_threshold=20, high_threshold=250, status="high",
        ),
    ]
    signals = mapper.map_to_nutrient_signals(classifications)
    assert signals == []
