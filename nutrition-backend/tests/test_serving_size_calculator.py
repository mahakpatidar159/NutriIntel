"""
Tests for ServingSizeCalculator (services/serving_size/calculator.py).

STATIC VERIFICATION ONLY — see HANDOFF.md §8. Never executed in this
sandbox (no pydantic/sqlalchemy available); verified via py_compile,
manual signature tracing against the domain repository ABCs, and the
AST-based undefined-name / ABC-completeness scripts described in
HANDOFF.md.
"""
import uuid

from app.domain.repositories.nutrient_repository import FoodNutrientRepository, NutrientRepository
from app.domain.repositories.reference_data_repository import UpperLimitRepository
from app.domain.repositories.serving_size_repository import ServingSizeRepository
from app.services.serving_size.calculator import ServingSizeCalculator


class _FoodNutrientLink:
    def __init__(self, nutrient_id, amount_per_100g):
        self.nutrient_id = nutrient_id
        self.amount_per_100g = amount_per_100g


class _Nutrient:
    def __init__(self, id_, name, unit):
        self.id = id_
        self.name = name
        self.unit = unit


class _ServingSize:
    def __init__(self, description, unit_type, gram_weight, is_default=False):
        self.description = description
        self.unit_type = unit_type
        self.gram_weight = gram_weight
        self.is_default = is_default


class _UpperLimit:
    def __init__(self, amount, unit):
        self.amount = amount
        self.unit = unit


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
    def __init__(self, servings_by_food=None):
        self._servings_by_food = servings_by_food or {}

    def list_for_food(self, food_id):
        return self._servings_by_food.get(food_id, [])

    def add(self, serving_size):
        return serving_size


class FakeUpperLimitRepo(UpperLimitRepository):
    def __init__(self, by_nutrient=None):
        self._by_nutrient = by_nutrient or {}

    def get_for_nutrient(self, nutrient_id, gender, age_years):
        return self._by_nutrient.get(nutrient_id)

    def add(self, upper_limit):
        return upper_limit


def _make_calculator(links_by_food, nutrients, servings_by_food=None, uls_by_nutrient=None):
    return ServingSizeCalculator(
        food_nutrient_repo=FakeFoodNutrientRepo(links_by_food),
        nutrient_repo=FakeNutrientRepo(nutrients),
        serving_size_repo=FakeServingSizeRepo(servings_by_food),
        upper_limit_repo=FakeUpperLimitRepo(uls_by_nutrient),
    )


def test_calculate_for_food_basic_math_with_no_serving_size_falls_back_to_grams():
    food_id, nutrient_id = uuid.uuid4(), uuid.uuid4()
    calc = _make_calculator(
        links_by_food={food_id: [_FoodNutrientLink(nutrient_id, 2.7)]},
        nutrients=[_Nutrient(nutrient_id, "Iron", "mg")],
    )

    result = calc.calculate_for_food(food_id, "Spinach", nutrient_id, required_amount=18.0,
                                      gender="female", age_years=30)

    assert result is not None
    assert result.household_measure is None  # no serving_sizes row -> grams fallback
    assert result.required_grams == round((18.0 / 2.7) * 100, 2)
    assert result.rounded_grams % 5 == 0  # fallback rounds to nearest 5g
    assert result.nutrient_contribution.nutrient_name == "Iron"
    assert not result.capped_by_upper_limit


def test_calculate_for_food_rounds_to_household_measure_when_available():
    food_id, nutrient_id = uuid.uuid4(), uuid.uuid4()
    calc = _make_calculator(
        links_by_food={food_id: [_FoodNutrientLink(nutrient_id, 10.0)]},
        nutrients=[_Nutrient(nutrient_id, "Vitamin C", "mg")],
        servings_by_food={food_id: [_ServingSize("1 piece", "count", 50.0, is_default=True)]},
    )

    # required_grams = 25/10*100 = 250g -> raw_quantity = 250/50 = 5.0 exactly
    result = calc.calculate_for_food(food_id, "Guava", nutrient_id, required_amount=25.0,
                                      gender="male", age_years=25)

    assert result.household_measure is not None
    assert result.household_measure.description == "1 piece"
    assert result.household_measure.quantity == 5.0
    assert result.rounded_grams == 250.0
    assert result.nutrient_contribution.contribution_percent == 100.0


def test_calculate_for_food_enforces_minimum_practical_quantity():
    food_id, nutrient_id = uuid.uuid4(), uuid.uuid4()
    calc = _make_calculator(
        links_by_food={food_id: [_FoodNutrientLink(nutrient_id, 1000.0)]},  # very nutrient-dense
        nutrients=[_Nutrient(nutrient_id, "Vitamin B12", "mcg")],
        servings_by_food={food_id: [_ServingSize("1 tbsp", "household_measure", 50.0, is_default=True)]},
    )
    # required_grams = 1/1000*100 = 0.1g -> raw_quantity = 0.1/50 = 0.002 -> would round to 0
    result = calc.calculate_for_food(food_id, "Liver Pate", nutrient_id, required_amount=1.0,
                                      gender="male", age_years=30)

    assert result.household_measure.quantity == 0.25  # floor enforced, never "0 tbsp"


def test_calculate_for_food_caps_at_upper_limit_and_flags_it():
    food_id, nutrient_id = uuid.uuid4(), uuid.uuid4()
    calc = _make_calculator(
        links_by_food={food_id: [_FoodNutrientLink(nutrient_id, 10.0)]},
        nutrients=[_Nutrient(nutrient_id, "Vitamin A", "mcg")],
        uls_by_nutrient={nutrient_id: _UpperLimit(50.0, "mcg")},
    )
    # required_grams = 1000/10*100 = 10000g (absurd) -> UL caps at (50/10)*100 = 500g
    result = calc.calculate_for_food(food_id, "Liver", nutrient_id, required_amount=1000.0,
                                      gender="female", age_years=30)

    assert result.capped_by_upper_limit is True
    assert result.nutrient_contribution.upper_limit_amount == 50.0
    assert result.rounded_grams <= 500.0
    assert "Upper Limit" in result.calculation_summary


def test_calculate_for_food_no_cap_when_under_upper_limit():
    food_id, nutrient_id = uuid.uuid4(), uuid.uuid4()
    calc = _make_calculator(
        links_by_food={food_id: [_FoodNutrientLink(nutrient_id, 10.0)]},
        nutrients=[_Nutrient(nutrient_id, "Iron", "mg")],
        uls_by_nutrient={nutrient_id: _UpperLimit(1000.0, "mg")},  # far above what's needed
    )
    result = calc.calculate_for_food(food_id, "Beans", nutrient_id, required_amount=18.0,
                                      gender="female", age_years=30)

    assert result.capped_by_upper_limit is False
    assert result.nutrient_contribution.upper_limit_amount == 1000.0  # still reported, just not binding


def test_calculate_for_food_returns_none_when_food_lacks_the_nutrient():
    food_id, nutrient_id = uuid.uuid4(), uuid.uuid4()
    calc = _make_calculator(
        links_by_food={food_id: []},  # no composition data for this nutrient
        nutrients=[_Nutrient(nutrient_id, "Iron", "mg")],
    )
    result = calc.calculate_for_food(food_id, "White Rice", nutrient_id, required_amount=18.0,
                                      gender="female", age_years=30)
    assert result is None


def test_calculate_for_food_returns_none_for_zero_amount_per_100g():
    """A food_nutrient row with 0.0 (e.g. a documented absence) must
    never be treated as an infinite-density source."""
    food_id, nutrient_id = uuid.uuid4(), uuid.uuid4()
    calc = _make_calculator(
        links_by_food={food_id: [_FoodNutrientLink(nutrient_id, 0.0)]},
        nutrients=[_Nutrient(nutrient_id, "Vitamin D", "mcg")],
    )
    result = calc.calculate_for_food(food_id, "White Rice", nutrient_id, required_amount=15.0,
                                      gender="female", age_years=30)
    assert result is None


def test_calculate_for_food_uses_default_serving_when_multiple_exist():
    food_id, nutrient_id = uuid.uuid4(), uuid.uuid4()
    calc = _make_calculator(
        links_by_food={food_id: [_FoodNutrientLink(nutrient_id, 10.0)]},
        nutrients=[_Nutrient(nutrient_id, "Iron", "mg")],
        servings_by_food={food_id: [
            _ServingSize("1 tbsp", "household_measure", 15.0, is_default=False),
            _ServingSize("1 cup", "household_measure", 240.0, is_default=True),
        ]},
    )
    result = calc.calculate_for_food(food_id, "Lentils", nutrient_id, required_amount=18.0,
                                      gender="female", age_years=30)
    assert result.household_measure.description == "1 cup"
