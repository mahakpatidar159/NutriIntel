"""
DTOs for Phase 5: Meal Planner.

Composes DTOs from the recommendation engine (`RecommendationReason`)
and the Serving Size Calculator (`NutrientContributionDTO`,
`HouseholdMeasureDTO`) directly — none of those are re-declared here,
per the project owner's "do not duplicate" instruction.
"""
from datetime import date
from uuid import UUID

from pydantic import BaseModel

from app.services.nutrition_intelligence.dto import RecommendationReason
from app.services.serving_size.dto import HouseholdMeasureDTO, NutrientContributionDTO

MEAL_SLOTS = ("breakfast", "morning_snack", "lunch", "evening_snack", "dinner")


class MealPlanItemDTO(BaseModel):
    """One scheduled food, in one meal slot, on one day. `reasons`
    is carried over verbatim from the food's original
    `FoodRecommendation` — the Explainability Engine's output is
    reused, not regenerated."""

    food_id: UUID
    food_name: str
    day_number: int
    meal_time: str  # one of MEAL_SLOTS
    quantity_grams: float
    household_measure: HouseholdMeasureDTO | None
    target_nutrient_id: UUID
    nutrient_contribution: NutrientContributionDTO
    reasons: list[RecommendationReason]


class MealPlanExclusionDTO(BaseModel):
    """Explainability for the negative case: a candidate that was
    available from the recommendation engine but was left out of the
    plan, and why — so the output isn't a silent subset."""

    food_id: UUID
    food_name: str
    reason: str


class MealPlanDTO(BaseModel):
    meal_plan_id: UUID
    user_id: UUID
    start_date: date
    duration_days: int
    status: str
    items: list[MealPlanItemDTO]
    excluded: list[MealPlanExclusionDTO]
