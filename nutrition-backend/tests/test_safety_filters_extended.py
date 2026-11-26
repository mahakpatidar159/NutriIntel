"""
Tests for the three SafetyFilter implementations not exercised by
test_food_ranking_engine.py: LifestyleRestrictionFilter,
MedicalContraindicationFilter, UpperLimitSafetyFilter. Closes a real
coverage gap found while reviewing the ranking layer for Phase 3 —
five safety filters are registered in api/deps.py but only two had
any test.

STATIC VERIFICATION ONLY — see HANDOFF.md §8.
"""
import uuid

from app.services.nutrition_intelligence.dto import (
    DietaryTagInfo,
    FoodCandidate,
    NutrientPriority,
    ReasonType,
    UserNutritionContext,
)
from app.services.nutrition_intelligence.ranking.safety_filters import (
    LifestyleRestrictionFilter,
    MedicalContraindicationFilter,
    UpperLimitSafetyFilter,
)


def _context(**overrides):
    defaults = dict(gender="female", age_years=30)
    defaults.update(overrides)
    return UserNutritionContext(**defaults)


# --- LifestyleRestrictionFilter ---

def test_lifestyle_filter_excludes_food_conflicting_with_vegan_restriction():
    filter_ = LifestyleRestrictionFilter()
    context = _context(lifestyle_restrictions=["vegan"])
    beef = FoodCandidate(
        food_id=uuid.uuid4(), name="Beef",
        dietary_tags=[DietaryTagInfo(name="vegan", category="lifestyle", presence="contains")],
    )
    # NOTE: "contains" here models "this food violates the vegan tag"
    # per the tag data convention documented in dto.py — presence
    # describes the tag's relationship to the food, not to the diet.
    result = filter_.check(beef, context)
    assert result is not None
    assert result.type == ReasonType.SAFETY_EXCLUSION
    assert "vegan" in result.message


def test_lifestyle_filter_passes_food_without_conflicting_tag():
    filter_ = LifestyleRestrictionFilter()
    context = _context(lifestyle_restrictions=["vegan"])
    lentils = FoodCandidate(food_id=uuid.uuid4(), name="Lentils", dietary_tags=[])
    assert filter_.check(lentils, context) is None


def test_lifestyle_filter_ignores_non_lifestyle_category_tags():
    """A 'vegan' name tagged under a different category (e.g. allergen)
    should not trigger the lifestyle filter — category must match too."""
    filter_ = LifestyleRestrictionFilter()
    context = _context(lifestyle_restrictions=["vegan"])
    food = FoodCandidate(
        food_id=uuid.uuid4(), name="Mislabeled",
        dietary_tags=[DietaryTagInfo(name="vegan", category="allergen", presence="contains")],
    )
    assert filter_.check(food, context) is None


def test_lifestyle_filter_passes_when_context_has_no_restrictions():
    filter_ = LifestyleRestrictionFilter()
    context = _context()
    beef = FoodCandidate(
        food_id=uuid.uuid4(), name="Beef",
        dietary_tags=[DietaryTagInfo(name="vegan", category="lifestyle", presence="contains")],
    )
    assert filter_.check(beef, context) is None


# --- MedicalContraindicationFilter ---

def test_medical_filter_excludes_contraindicated_food():
    filter_ = MedicalContraindicationFilter()
    context = _context(medical_conditions=["ckd"])
    high_potassium = FoodCandidate(
        food_id=uuid.uuid4(), name="Banana",
        dietary_tags=[DietaryTagInfo(name="ckd", category="medical_contraindication", presence="contains")],
    )
    result = filter_.check(high_potassium, context)
    assert result is not None
    assert result.type == ReasonType.SAFETY_EXCLUSION
    assert "ckd" in result.message


def test_medical_filter_passes_food_not_flagged_for_users_condition():
    filter_ = MedicalContraindicationFilter()
    context = _context(medical_conditions=["ckd"])
    food = FoodCandidate(
        food_id=uuid.uuid4(), name="Rice",
        dietary_tags=[DietaryTagInfo(name="diabetes", category="medical_contraindication", presence="contains")],
    )
    assert filter_.check(food, context) is None


def test_medical_filter_passes_when_no_conditions_supplied():
    filter_ = MedicalContraindicationFilter()
    context = _context()
    food = FoodCandidate(
        food_id=uuid.uuid4(), name="Banana",
        dietary_tags=[DietaryTagInfo(name="ckd", category="medical_contraindication", presence="contains")],
    )
    assert filter_.check(food, context) is None


# --- UpperLimitSafetyFilter ---

def test_upper_limit_filter_flags_caution_without_excluding():
    sodium_id = uuid.uuid4()
    filter_ = UpperLimitSafetyFilter(upper_limits_by_nutrient={sodium_id: 2000.0}, caution_threshold_percent=30.0)
    context = _context(
        nutrient_priorities=[NutrientPriority(nutrient_id=sodium_id, direction="limit", weight=1.0)]
    )
    salty_food = FoodCandidate(food_id=uuid.uuid4(), name="Instant Noodles", nutrient_amounts={sodium_id: 900.0})

    result = filter_.check(salty_food, context)
    assert result is not None
    assert result.type == ReasonType.UPPER_LIMIT_CAUTION  # caution, not exclusion
    assert "45%" in result.message  # 900/2000 = 45%


def test_upper_limit_filter_no_caution_below_threshold():
    sodium_id = uuid.uuid4()
    filter_ = UpperLimitSafetyFilter(upper_limits_by_nutrient={sodium_id: 2000.0}, caution_threshold_percent=30.0)
    context = _context(
        nutrient_priorities=[NutrientPriority(nutrient_id=sodium_id, direction="limit", weight=1.0)]
    )
    low_sodium_food = FoodCandidate(food_id=uuid.uuid4(), name="Apple", nutrient_amounts={sodium_id: 10.0})
    assert filter_.check(low_sodium_food, context) is None


def test_upper_limit_filter_ignores_increase_priorities():
    """UL caution only applies to nutrients the user is told to
    LIMIT — a nutrient they're trying to increase shouldn't trigger it
    even if it happens to have a UL on file."""
    iron_id = uuid.uuid4()
    filter_ = UpperLimitSafetyFilter(upper_limits_by_nutrient={iron_id: 45.0})
    context = _context(
        nutrient_priorities=[NutrientPriority(nutrient_id=iron_id, direction="increase", weight=1.0)]
    )
    food = FoodCandidate(food_id=uuid.uuid4(), name="Liver", nutrient_amounts={iron_id: 40.0})
    assert filter_.check(food, context) is None


def test_upper_limit_filter_handles_missing_ul_or_amount_gracefully():
    sodium_id = uuid.uuid4()
    filter_ = UpperLimitSafetyFilter(upper_limits_by_nutrient={})  # no UL data available
    context = _context(
        nutrient_priorities=[NutrientPriority(nutrient_id=sodium_id, direction="limit", weight=1.0)]
    )
    food = FoodCandidate(food_id=uuid.uuid4(), name="Instant Noodles", nutrient_amounts={sodium_id: 900.0})
    assert filter_.check(food, context) is None  # no data -> no caution, never guessed
