"""
Exercises the ranking engine, safety filters, explainability engine,
and confidence scorer together against in-memory data — no database
required, demonstrating the layer is independently testable per
ARCHITECTURE's dependency-injection design.
"""
import uuid

import pytest

from app.services.nutrition_intelligence.confidence import ConfidenceScorer
from app.services.nutrition_intelligence.dto import (
    DietaryTagInfo,
    FoodCandidate,
    InteractionDTO,
    NutrientPriority,
    UserNutritionContext,
)
from app.services.nutrition_intelligence.explainability import ExplainabilityEngine
from app.services.nutrition_intelligence.ranking.engine import FoodRankingEngine
from app.services.nutrition_intelligence.ranking.rule_based_strategy import RuleBasedRankingStrategy
from app.services.nutrition_intelligence.ranking.safety_filters import (
    AllergenSafetyFilter,
    PregnancySafetyFilter,
    ReligiousRestrictionFilter,
)


@pytest.fixture
def iron_id():
    return uuid.uuid4()


@pytest.fixture
def context(iron_id):
    return UserNutritionContext(
        gender="female",
        age_years=30,
        allergen_tags=["peanut"],
        nutrient_priorities=[NutrientPriority(nutrient_id=iron_id, direction="increase", weight=0.9)],
    )


@pytest.fixture
def spinach(iron_id):
    return FoodCandidate(food_id=uuid.uuid4(), name="Spinach", nutrient_amounts={iron_id: 2.7})


@pytest.fixture
def peanut_butter(iron_id):
    return FoodCandidate(
        food_id=uuid.uuid4(),
        name="Peanut Butter",
        nutrient_amounts={iron_id: 1.9},
        dietary_tags=[DietaryTagInfo(name="peanut", category="allergen", presence="contains")],
    )


@pytest.fixture
def engine():
    return FoodRankingEngine(
        safety_filters=[AllergenSafetyFilter(), ReligiousRestrictionFilter(), PregnancySafetyFilter()],
        ranking_strategy=RuleBasedRankingStrategy(),
    )


def test_allergen_food_is_excluded(engine, context, spinach, peanut_butter):
    ranked = engine.rank([spinach, peanut_butter], context, {}, {})
    excluded = {r.candidate.name: r for r in ranked if r.excluded}
    assert "Peanut Butter" in excluded
    assert "allergen" in excluded["Peanut Butter"].exclusion_reason.message


def test_safe_food_is_scored_and_ranked_first(engine, context, spinach, peanut_butter):
    ranked = engine.rank([spinach, peanut_butter], context, {}, {})
    assert ranked[0].candidate.name == "Spinach"
    assert ranked[0].excluded is False
    assert ranked[0].score_breakdown.total_score > 0


def test_bioavailability_and_interactions_increase_score(engine, context, spinach, iron_id):
    baseline = engine.rank([spinach], context, {}, {})[0].score_breakdown.total_score

    bio = {iron_id: 15.0}
    interactions = {
        iron_id: [
            InteractionDTO(
                interaction_type="synergistic",
                absorption_modifier_percent=30.0,
                effect_description="Vitamin C improves absorption",
                counterpart_name="Vitamin C",
            )
        ]
    }
    boosted = engine.rank([spinach], context, bio, interactions)[0].score_breakdown.total_score
    assert boosted > baseline


def test_explainability_engine_caps_and_sorts_reasons(engine, context, spinach, iron_id):
    bio = {iron_id: 15.0}
    interactions = {
        iron_id: [
            InteractionDTO(
                interaction_type="synergistic",
                absorption_modifier_percent=30.0,
                effect_description="Vitamin C improves absorption",
                counterpart_name="Vitamin C",
            )
        ]
    }
    ranked = engine.rank([spinach], context, bio, interactions)[0]
    explain = ExplainabilityEngine(max_reasons=2)
    reasons = explain.explain(ranked.score_breakdown.reasons, ranked.caution_reasons)
    assert len(reasons) <= 2
    # sorted by |impact| descending
    assert all(
        abs(reasons[i].score_contribution) >= abs(reasons[i + 1].score_contribution)
        for i in range(len(reasons) - 1)
    )


def test_confidence_reflects_data_completeness(context, spinach, iron_id):
    scorer = ConfidenceScorer()
    with_data = scorer.score(spinach, context, {}, {iron_id: 15.0}, {iron_id: []})
    without_data = scorer.score(spinach, context, {}, {}, {})
    assert with_data.overall > without_data.overall


def test_religious_restriction_excludes_uncertified_food(iron_id):
    engine = FoodRankingEngine(
        safety_filters=[ReligiousRestrictionFilter()], ranking_strategy=RuleBasedRankingStrategy()
    )
    context = UserNutritionContext(gender="male", age_years=40, religious_restrictions=["halal"])
    uncertified = FoodCandidate(food_id=uuid.uuid4(), name="Mystery Meat", nutrient_amounts={})
    ranked = engine.rank([uncertified], context, {}, {})
    assert ranked[0].excluded is True
