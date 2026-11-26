"""
Tests for MealPlannerService (services/meal_planner/meal_planner_service.py).

Builds real `FoodRecommendation`/`ServingSizeBreakdown` objects (the
exact DTOs the Recommendation Engine and Serving Size Calculator
already produce) to prove genuine composition, not a parallel
test-only contract — same approach as test_recommendation_service.py
and test_serving_size_service.py.

STATIC VERIFICATION ONLY — see HANDOFF.md §8. Never executed in this
sandbox. Verified via py_compile, manual signature tracing, and the
AST-based undefined-name / ABC-completeness scripts described in
HANDOFF.md.
"""
import uuid
from datetime import date

from app.domain.repositories.condition_and_alias_repository import MedicalConditionRepository
from app.domain.repositories.food_repository import FoodRepository
from app.domain.repositories.meal_plan_repository import MealPlanRepository
from app.services.meal_planner.meal_planner_service import MealPlannerService
from app.services.nutrition_intelligence.dto import ConfidenceBreakdown, FoodRecommendation
from app.services.serving_size.dto import HouseholdMeasureDTO, NutrientContributionDTO, ServingSizeBreakdown


class _Food:
    def __init__(self, id_, name, category_id=None):
        self.id = id_
        self.name = name
        self.category_id = category_id


class _MedicalCondition:
    def __init__(self, id_, name):
        self.id = id_
        self.name = name


class _ConditionFoodRule:
    def __init__(self, rule_type, food_id=None, food_category_id=None):
        self.rule_type = rule_type
        self.food_id = food_id
        self.food_category_id = food_category_id


class _ConditionNutrientRule:
    def __init__(self, rule_type, nutrient_id, max_amount):
        self.rule_type = rule_type
        self.nutrient_id = nutrient_id
        self.max_amount = max_amount


class FakeMedicalConditionRepo(MedicalConditionRepository):
    def __init__(self, conditions=None, food_rules=None, nutrient_rules=None):
        self._by_name = {c.name: c for c in (conditions or [])}
        self._food_rules = food_rules or {}  # condition_id -> list[_ConditionFoodRule]
        self._nutrient_rules = nutrient_rules or {}  # condition_id -> list[_ConditionNutrientRule]

    def get_by_name(self, name):
        return self._by_name.get(name)

    def add(self, condition):
        return condition

    def get_nutrient_rules(self, condition_id):
        return self._nutrient_rules.get(condition_id, [])

    def get_food_rules(self, condition_id):
        return self._food_rules.get(condition_id, [])

    def add_nutrient_rule(self, rule):
        return rule

    def add_food_rule(self, rule):
        return rule


class FakeFoodRepo(FoodRepository):
    def __init__(self, foods):
        self._by_id = {f.id: f for f in foods}

    def get_by_id(self, food_id):
        return self._by_id.get(food_id)

    def get_by_source_ref(self, source, source_ref_id):
        return None

    def get_by_name(self, name):
        return next((f for f in self._by_id.values() if f.name == name), None)

    def search_by_name(self, query, limit=20, offset=0):
        return []

    def list_by_category(self, category_id, limit=20, offset=0):
        return []

    def add(self, food):
        return food

    def update(self, food):
        return food

    def delete(self, food_id):
        return None


class FakeMealPlanRepo(MealPlanRepository):
    def __init__(self):
        self.saved = []

    def get_by_id(self, meal_plan_id):
        return next((p for p in self.saved if p.id == meal_plan_id), None)

    def list_for_user(self, user_id, limit=20, offset=0):
        return [p for p in self.saved if p.user_id == user_id]

    def add(self, meal_plan):
        meal_plan.id = uuid.uuid4()
        for item in meal_plan.items:
            item.id = uuid.uuid4()
        self.saved.append(meal_plan)
        return meal_plan


def _recommendation(food_id, food_name, score=0.5):
    return FoodRecommendation(
        food_id=food_id, food_name=food_name, score=score, reasons=[],
        confidence=ConfidenceBreakdown(
            overall=0.7, data_completeness=0.8, signal_strength=0.6, interaction_data_availability=0.5
        ),
    )


def _breakdown(food_id, food_name, nutrient_id, grams, supplied_amount=10.0, nutrient_name="Iron", unit="mg"):
    return ServingSizeBreakdown(
        food_id=food_id, food_name=food_name, target_nutrient_id=nutrient_id,
        required_grams=grams, rounded_grams=grams,
        household_measure=HouseholdMeasureDTO(
            description="1 serving", unit_type="household_measure", quantity=1.0,
            gram_weight_per_unit=grams, total_gram_weight=grams,
        ),
        nutrient_contribution=NutrientContributionDTO(
            nutrient_id=nutrient_id, nutrient_name=nutrient_name, unit=unit,
            amount_per_100g=10.0, required_amount=18.0, supplied_amount=supplied_amount,
            contribution_percent=50.0,
        ),
        capped_by_upper_limit=False,
        calculation_summary=f"1 serving of {food_name} supplies {nutrient_name}.",
    )


def _build_service(foods=None, conditions=None, food_rules=None, nutrient_rules=None):
    meal_plan_repo = FakeMealPlanRepo()
    service = MealPlannerService(
        medical_condition_repo=FakeMedicalConditionRepo(conditions, food_rules, nutrient_rules),
        food_repo=FakeFoodRepo(foods or []),
        meal_plan_repo=meal_plan_repo,
    )
    return service, meal_plan_repo


def test_generate_meal_plan_fills_all_five_slots_with_five_distinct_foods():
    nutrient_id = uuid.uuid4()
    foods = [(uuid.uuid4(), f"Food {i}") for i in range(5)]
    recommendations = [_recommendation(fid, name) for fid, name in foods]
    breakdowns = [_breakdown(fid, name, nutrient_id, grams=50.0 + i * 20) for i, (fid, name) in enumerate(foods)]

    service, repo = _build_service()
    plan = service.generate_meal_plan(
        user_id=uuid.uuid4(), recommendations=recommendations, serving_breakdowns=breakdowns,
        start_date=date(2026, 8, 1), duration_days=1,
    )

    assert len(plan.items) == 5
    assert {item.meal_time for item in plan.items} == {
        "breakfast", "morning_snack", "lunch", "evening_snack", "dinner"
    }
    assert len(repo.saved) == 1
    assert len(repo.saved[0].items) == 5


def test_generate_meal_plan_prioritizes_main_meals_when_candidates_are_scarce():
    nutrient_id = uuid.uuid4()
    foods = [(uuid.uuid4(), f"Food {i}") for i in range(3)]  # only 3 distinct foods
    recommendations = [_recommendation(fid, name) for fid, name in foods]
    breakdowns = [_breakdown(fid, name, nutrient_id, grams=100.0) for fid, name in foods]

    service, _ = _build_service()
    plan = service.generate_meal_plan(
        user_id=uuid.uuid4(), recommendations=recommendations, serving_breakdowns=breakdowns,
        start_date=date(2026, 8, 1), duration_days=1,
    )

    assert len(plan.items) == 3
    slots_used = {item.meal_time for item in plan.items}
    assert slots_used == {"lunch", "dinner", "breakfast"}  # snacks omitted, mains filled first


def test_generate_meal_plan_avoids_duplicate_food_within_a_day():
    """Two breakdowns for the SAME food (e.g. sized against two
    different nutrient targets) should only occupy one slot per day,
    not two."""
    food_id = uuid.uuid4()
    other_food_id = uuid.uuid4()
    iron_id, vitamin_c_id = uuid.uuid4(), uuid.uuid4()
    recommendations = [_recommendation(food_id, "Spinach"), _recommendation(other_food_id, "Rice")]
    breakdowns = [
        _breakdown(food_id, "Spinach", iron_id, grams=100.0),
        _breakdown(food_id, "Spinach", vitamin_c_id, grams=150.0),  # same food, different nutrient
        _breakdown(other_food_id, "Rice", iron_id, grams=200.0),
    ]

    service, _ = _build_service()
    plan = service.generate_meal_plan(
        user_id=uuid.uuid4(), recommendations=recommendations, serving_breakdowns=breakdowns,
        start_date=date(2026, 8, 1), duration_days=1,
    )

    food_ids_used = [item.food_id for item in plan.items]
    assert len(food_ids_used) == len(set(food_ids_used))  # no duplicates on day 1
    assert len(plan.items) == 2  # only 2 distinct foods available


def test_generate_meal_plan_spans_multiple_days():
    nutrient_id = uuid.uuid4()
    foods = [(uuid.uuid4(), f"Food {i}") for i in range(5)]
    recommendations = [_recommendation(fid, name) for fid, name in foods]
    breakdowns = [_breakdown(fid, name, nutrient_id, grams=100.0) for fid, name in foods]

    service, _ = _build_service()
    plan = service.generate_meal_plan(
        user_id=uuid.uuid4(), recommendations=recommendations, serving_breakdowns=breakdowns,
        start_date=date(2026, 8, 1), duration_days=3,
    )

    day_numbers = {item.day_number for item in plan.items}
    assert day_numbers == {1, 2, 3}
    assert plan.duration_days == 3


def test_generate_meal_plan_excludes_food_by_disease_food_rule():
    banana_id = uuid.uuid4()
    rice_id = uuid.uuid4()
    nutrient_id = uuid.uuid4()
    ckd = _MedicalCondition(uuid.uuid4(), "Chronic Kidney Disease")

    service, _ = _build_service(
        conditions=[ckd],
        food_rules={ckd.id: [_ConditionFoodRule("avoid", food_id=banana_id)]},
    )

    recommendations = [_recommendation(banana_id, "Banana"), _recommendation(rice_id, "Rice")]
    breakdowns = [
        _breakdown(banana_id, "Banana", nutrient_id, grams=100.0),
        _breakdown(rice_id, "Rice", nutrient_id, grams=150.0),
    ]

    plan = service.generate_meal_plan(
        user_id=uuid.uuid4(), recommendations=recommendations, serving_breakdowns=breakdowns,
        start_date=date(2026, 8, 1), duration_days=1,
        medical_conditions=["Chronic Kidney Disease"],
    )

    food_names_in_plan = {item.food_name for item in plan.items}
    assert "Banana" not in food_names_in_plan
    assert "Rice" in food_names_in_plan
    assert any(e.food_name == "Banana" for e in plan.excluded)


def test_generate_meal_plan_excludes_food_by_disease_food_category_rule():
    dairy_category_id = uuid.uuid4()
    milk_id = uuid.uuid4()
    nutrient_id = uuid.uuid4()
    condition = _MedicalCondition(uuid.uuid4(), "Lactose Intolerance")

    service, _ = _build_service(
        foods=[_Food(milk_id, "Milk", category_id=dairy_category_id)],
        conditions=[condition],
        food_rules={condition.id: [_ConditionFoodRule("avoid", food_category_id=dairy_category_id)]},
    )

    recommendations = [_recommendation(milk_id, "Milk")]
    breakdowns = [_breakdown(milk_id, "Milk", nutrient_id, grams=200.0)]

    plan = service.generate_meal_plan(
        user_id=uuid.uuid4(), recommendations=recommendations, serving_breakdowns=breakdowns,
        start_date=date(2026, 8, 1), duration_days=1,
        medical_conditions=["Lactose Intolerance"],
    )

    assert plan.items == []
    assert len(plan.excluded) == 1


def test_generate_meal_plan_excludes_food_exceeding_disease_nutrient_limit():
    food_id = uuid.uuid4()
    sodium_id = uuid.uuid4()
    condition = _MedicalCondition(uuid.uuid4(), "Hypertension")

    service, _ = _build_service(
        conditions=[condition],
        nutrient_rules={condition.id: [_ConditionNutrientRule("limit", sodium_id, max_amount=5.0)]},
    )

    recommendations = [_recommendation(food_id, "Salted Chips")]
    breakdowns = [_breakdown(
        food_id, "Salted Chips", sodium_id, grams=100.0,
        supplied_amount=50.0,  # exceeds the condition's 5.0 limit
        nutrient_name="Sodium", unit="mg",
    )]

    plan = service.generate_meal_plan(
        user_id=uuid.uuid4(), recommendations=recommendations, serving_breakdowns=breakdowns,
        start_date=date(2026, 8, 1), duration_days=1,
        medical_conditions=["Hypertension"],
    )

    assert plan.items == []
    assert "limit" in plan.excluded[0].reason


def test_generate_meal_plan_unknown_condition_name_does_not_crash_and_excludes_nothing():
    food_id = uuid.uuid4()
    nutrient_id = uuid.uuid4()
    service, _ = _build_service()  # no conditions registered at all

    recommendations = [_recommendation(food_id, "Apple")]
    breakdowns = [_breakdown(food_id, "Apple", nutrient_id, grams=100.0)]

    plan = service.generate_meal_plan(
        user_id=uuid.uuid4(), recommendations=recommendations, serving_breakdowns=breakdowns,
        start_date=date(2026, 8, 1), duration_days=1,
        medical_conditions=["Some Condition Not In The Catalog"],
    )

    assert len(plan.items) == 1
    assert plan.excluded == []


def test_generate_meal_plan_rotates_assignments_across_days_for_variety():
    """Regression test for a rotation bug found by hand-tracing during
    Phase 5 development: offsetting by len(MEAL_SLOTS) per day repeats
    identically whenever candidate count evenly divides that offset
    (e.g. exactly 5 candidates -> every day was identical). Offsetting
    by 1 per day fixes it — this test locks that in."""
    nutrient_id = uuid.uuid4()
    foods = [(uuid.uuid4(), f"Food {i}") for i in range(5)]  # exactly 5 -> triggers the old bug
    recommendations = [_recommendation(fid, name) for fid, name in foods]
    breakdowns = [_breakdown(fid, name, nutrient_id, grams=100.0) for fid, name in foods]

    service, _ = _build_service()
    plan = service.generate_meal_plan(
        user_id=uuid.uuid4(), recommendations=recommendations, serving_breakdowns=breakdowns,
        start_date=date(2026, 8, 1), duration_days=2,
    )

    day1_foods = [item.food_id for item in plan.items if item.day_number == 1]
    day2_foods = [item.food_id for item in plan.items if item.day_number == 2]
    # Same slot -> different food between the two days (rotation actually moved).
    assert day1_foods != day2_foods


def test_generate_meal_plan_with_no_safe_candidates_returns_empty_items():
    service, repo = _build_service()
    plan = service.generate_meal_plan(
        user_id=uuid.uuid4(), recommendations=[], serving_breakdowns=[],
        start_date=date(2026, 8, 1), duration_days=1,
    )
    assert plan.items == []
    assert len(repo.saved) == 1  # still persists an empty draft plan, doesn't crash


def test_generate_meal_plan_reuses_recommendation_reasons_verbatim():
    from app.services.nutrition_intelligence.dto import ReasonType, RecommendationReason

    food_id = uuid.uuid4()
    nutrient_id = uuid.uuid4()
    reason = RecommendationReason(
        type=ReasonType.NUTRIENT_MATCH, nutrient_id=nutrient_id,
        message="Rich in Iron, addressing your deficiency.", score_contribution=0.4,
    )
    recommendation = FoodRecommendation(
        food_id=food_id, food_name="Spinach", score=0.8, reasons=[reason],
        confidence=ConfidenceBreakdown(
            overall=0.7, data_completeness=0.8, signal_strength=0.6, interaction_data_availability=0.5
        ),
    )
    breakdowns = [_breakdown(food_id, "Spinach", nutrient_id, grams=100.0)]

    service, _ = _build_service()
    plan = service.generate_meal_plan(
        user_id=uuid.uuid4(), recommendations=[recommendation], serving_breakdowns=breakdowns,
        start_date=date(2026, 8, 1), duration_days=1,
    )

    assert plan.items[0].reasons == [reason]
