"""
Tests for ServingSizeService (services/serving_size/service.py).

Deliberately builds real `FoodRecommendation`/`NutrientPriority`
objects (the exact DTOs `NutritionRecommendationService` already
produces) rather than a parallel test-only shape — this is what
proves the Serving Size Calculator genuinely composes with the
existing recommendation engine's output instead of assuming a
different contract.

STATIC VERIFICATION ONLY — see HANDOFF.md §8.
"""
import uuid

from app.domain.repositories.reference_data_repository import RDARepository
from app.services.nutrition_intelligence.dto import (
    ConfidenceBreakdown,
    FoodRecommendation,
    NutrientPriority,
)
from app.services.serving_size.calculator import ServingSizeCalculator
from app.services.serving_size.service import ServingSizeService

# Reuse the same minimal fakes as test_serving_size_calculator.py,
# duplicated locally per this project's established "keep each test
# file independently runnable" convention.
from app.domain.repositories.nutrient_repository import FoodNutrientRepository, NutrientRepository
from app.domain.repositories.reference_data_repository import UpperLimitRepository
from app.domain.repositories.serving_size_repository import ServingSizeRepository


class _FoodNutrientLink:
    def __init__(self, nutrient_id, amount_per_100g):
        self.nutrient_id = nutrient_id
        self.amount_per_100g = amount_per_100g


class _Nutrient:
    def __init__(self, id_, name, unit):
        self.id = id_
        self.name = name
        self.unit = unit


class _RDA:
    def __init__(self, amount):
        self.amount = amount


class FakeFoodNutrientRepo(FoodNutrientRepository):
    def __init__(self, links_by_food):
        self._links_by_food = links_by_food

    def upsert(self, food_nutrient):
        return food_nutrient

    def list_for_food(self, food_id):
        return self._links_by_food.get(food_id, [])


class FakeNutrientRepo(NutrientRepository):
    def __init__(self, nutrients):
        self._by_id = {n.id: n for n in nutrients}

    def get_by_id(self, nutrient_id):
        return self._by_id.get(nutrient_id)

    def get_by_name(self, name):
        return next((n for n in self._by_id.values() if n.name == name), None)

    def list_all(self, limit=100, offset=0):
        return list(self._by_id.values())

    def add(self, nutrient):
        return nutrient


class FakeServingSizeRepo(ServingSizeRepository):
    def list_for_food(self, food_id):
        return []

    def add(self, serving_size):
        return serving_size


class FakeUpperLimitRepo(UpperLimitRepository):
    def get_for_nutrient(self, nutrient_id, gender, age_years):
        return None

    def add(self, upper_limit):
        return upper_limit


class FakeRDARepo(RDARepository):
    def __init__(self, by_nutrient=None):
        self._by_nutrient = by_nutrient or {}

    def get_for_nutrient(self, nutrient_id, gender, age_years, life_stage=None):
        return self._by_nutrient.get(nutrient_id)

    def add(self, rda):
        return rda


def _recommendation(food_id, food_name):
    return FoodRecommendation(
        food_id=food_id, food_name=food_name, score=0.5, reasons=[],
        confidence=ConfidenceBreakdown(
            overall=0.7, data_completeness=0.8, signal_strength=0.6, interaction_data_availability=0.5
        ),
    )


def _build_service(links_by_food, nutrients, rda_by_nutrient):
    calculator = ServingSizeCalculator(
        food_nutrient_repo=FakeFoodNutrientRepo(links_by_food),
        nutrient_repo=FakeNutrientRepo(nutrients),
        serving_size_repo=FakeServingSizeRepo(),
        upper_limit_repo=FakeUpperLimitRepo(),
    )
    return ServingSizeService(calculator=calculator, rda_repo=FakeRDARepo(rda_by_nutrient))


def test_build_servings_sizes_every_recommended_food_against_the_rda_target():
    iron_id = uuid.uuid4()
    spinach_id, lentils_id = uuid.uuid4(), uuid.uuid4()
    service = _build_service(
        links_by_food={
            spinach_id: [_FoodNutrientLink(iron_id, 2.7)],
            lentils_id: [_FoodNutrientLink(iron_id, 3.3)],
        },
        nutrients=[_Nutrient(iron_id, "Iron", "mg")],
        rda_by_nutrient={iron_id: _RDA(18.0)},
    )

    breakdowns = service.build_servings(
        recommendations=[_recommendation(spinach_id, "Spinach"), _recommendation(lentils_id, "Lentils")],
        nutrient_priorities=[NutrientPriority(nutrient_id=iron_id, direction="increase", weight=0.9)],
        gender="female", age_years=30,
    )

    assert len(breakdowns) == 2
    assert {b.food_name for b in breakdowns} == {"Spinach", "Lentils"}
    assert all(b.target_nutrient_id == iron_id for b in breakdowns)


def test_build_servings_ignores_limit_direction_priorities():
    """Sizing a serving to 'reach' a limit target isn't this
    calculator's job (that's the ranking engine's safety-filter
    concern) — 'limit' priorities must be skipped entirely, not
    misinterpreted as a target to hit."""
    sodium_id = uuid.uuid4()
    food_id = uuid.uuid4()
    service = _build_service(
        links_by_food={food_id: [_FoodNutrientLink(sodium_id, 500.0)]},
        nutrients=[_Nutrient(sodium_id, "Sodium", "mg")],
        rda_by_nutrient={sodium_id: _RDA(2000.0)},
    )

    breakdowns = service.build_servings(
        recommendations=[_recommendation(food_id, "Pickles")],
        nutrient_priorities=[NutrientPriority(nutrient_id=sodium_id, direction="limit", weight=0.9)],
        gender="female", age_years=30,
    )
    assert breakdowns == []


def test_build_servings_skips_nutrient_with_no_known_rda():
    zinc_id = uuid.uuid4()
    food_id = uuid.uuid4()
    service = _build_service(
        links_by_food={food_id: [_FoodNutrientLink(zinc_id, 5.0)]},
        nutrients=[_Nutrient(zinc_id, "Zinc", "mg")],
        rda_by_nutrient={},  # no RDA on file for this demographic
    )

    breakdowns = service.build_servings(
        recommendations=[_recommendation(food_id, "Pumpkin Seeds")],
        nutrient_priorities=[NutrientPriority(nutrient_id=zinc_id, direction="increase", weight=0.7)],
        gender="male", age_years=45,
    )
    assert breakdowns == []  # never guesses a target — skips instead


def test_build_servings_skips_foods_that_dont_actually_contain_the_nutrient():
    iron_id = uuid.uuid4()
    spinach_id, white_bread_id = uuid.uuid4(), uuid.uuid4()
    service = _build_service(
        links_by_food={
            spinach_id: [_FoodNutrientLink(iron_id, 2.7)],
            white_bread_id: [],  # no iron data
        },
        nutrients=[_Nutrient(iron_id, "Iron", "mg")],
        rda_by_nutrient={iron_id: _RDA(18.0)},
    )

    breakdowns = service.build_servings(
        recommendations=[_recommendation(spinach_id, "Spinach"), _recommendation(white_bread_id, "White Bread")],
        nutrient_priorities=[NutrientPriority(nutrient_id=iron_id, direction="increase", weight=0.9)],
        gender="female", age_years=30,
    )
    assert len(breakdowns) == 1
    assert breakdowns[0].food_name == "Spinach"


def test_build_servings_with_no_priorities_returns_empty_list():
    service = _build_service(links_by_food={}, nutrients=[], rda_by_nutrient={})
    breakdowns = service.build_servings(
        recommendations=[_recommendation(uuid.uuid4(), "Anything")],
        nutrient_priorities=[],
        gender="male", age_years=30,
    )
    assert breakdowns == []


def test_build_servings_handles_multiple_priorities_across_shared_foods():
    iron_id, vitamin_c_id = uuid.uuid4(), uuid.uuid4()
    food_id = uuid.uuid4()
    service = _build_service(
        links_by_food={food_id: [_FoodNutrientLink(iron_id, 2.7), _FoodNutrientLink(vitamin_c_id, 28.1)]},
        nutrients=[_Nutrient(iron_id, "Iron", "mg"), _Nutrient(vitamin_c_id, "Vitamin C", "mg")],
        rda_by_nutrient={iron_id: _RDA(18.0), vitamin_c_id: _RDA(65.0)},
    )

    breakdowns = service.build_servings(
        recommendations=[_recommendation(food_id, "Spinach")],
        nutrient_priorities=[
            NutrientPriority(nutrient_id=iron_id, direction="increase", weight=0.9),
            NutrientPriority(nutrient_id=vitamin_c_id, direction="increase", weight=0.6),
        ],
        gender="female", age_years=30,
    )
    # One breakdown per (food, nutrient) pair -> 2 breakdowns for 1 food, 2 priorities
    assert len(breakdowns) == 2
    assert {b.target_nutrient_id for b in breakdowns} == {iron_id, vitamin_c_id}
