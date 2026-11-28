"""
Meal Plan endpoints (Phase 5). Generation composes the existing
Recommendation Engine's and Serving Size Calculator's output — the
client is expected to have already called those endpoints and passes
the results through here, unmodified.
"""
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, get_meal_plan_repository, get_meal_planner_service
from app.services.auth.dto import UserDTO
from app.domain.repositories.meal_plan_repository import MealPlanRepository
from app.services.meal_planner.dto import MealPlanDTO
from app.services.meal_planner.meal_planner_service import MealPlannerService
from app.services.nutrition_intelligence.dto import FoodRecommendation
from app.services.serving_size.dto import ServingSizeBreakdown

router = APIRouter(prefix="/meal-plans", tags=["Meal Plans"])


class GenerateMealPlanRequest(BaseModel):
    # No user_id: the owner is always the authenticated user (a leftover
    # `user_id` from an old client is ignored, never trusted).
    recommendations: list[FoodRecommendation] = Field(
        min_length=1,
        description="Output of POST /recommendations/from-biomarkers or /from-priorities — passed through as-is.",
    )
    serving_breakdowns: list[ServingSizeBreakdown] = Field(
        min_length=1,
        description="Output of POST /serving-sizes/calculate — passed through as-is.",
    )
    start_date: date
    duration_days: int = Field(default=7, ge=1, le=30)
    medical_conditions: list[str] = Field(
        default_factory=list,
        description=(
            "MedicalCondition catalog names (e.g. 'Chronic Kidney Disease'). NOTE: this is a "
            "separate identifier space from UserNutritionContext.medical_conditions, which is "
            "DietaryTag-based — see HANDOFF.md for the known inconsistency."
        ),
    )


@router.post("", response_model=MealPlanDTO)
def generate_meal_plan(
    body: GenerateMealPlanRequest,
    current_user: UserDTO = Depends(get_current_user),
    service: MealPlannerService = Depends(get_meal_planner_service),
):
    """
    Schedules already-ranked, already-sized foods into breakfast /
    morning snack / lunch / evening snack / dinner across
    `duration_days`, applying disease-specific rules on top (the one
    piece of logic this endpoint newly adds — see
    meal_planner_service.py's module docstring for why).
    """
    return service.generate_meal_plan(
        user_id=current_user.id,
        recommendations=body.recommendations,
        serving_breakdowns=body.serving_breakdowns,
        start_date=body.start_date,
        duration_days=body.duration_days,
        medical_conditions=body.medical_conditions,
    )


@router.get("/{meal_plan_id}")
def get_meal_plan(
    meal_plan_id: UUID,
    current_user: UserDTO = Depends(get_current_user),
    repo: MealPlanRepository = Depends(get_meal_plan_repository),
):
    """
    Returns the persisted plan's stored fields (id, user, dates,
    status, items' food/day/slot/quantity). Does NOT re-attach
    `reasons`/`nutrient_contribution`/`household_measure` — those are
    explainability data from the generating call, not columns on
    `meal_plan_items`, and re-deriving them here would mean
    re-running the recommendation/serving-size pipeline for a plan
    that already exists. Full explainable output is only available
    from the generation response itself.
    """
    meal_plan = repo.get_by_id(meal_plan_id)
    # someone else's plan is reported exactly like a missing one (no ID probing)
    if meal_plan is None or meal_plan.user_id != current_user.id:
        raise HTTPException(status_code=404, detail=f"Meal plan {meal_plan_id} not found")
    return {
        "meal_plan_id": meal_plan.id,
        "user_id": meal_plan.user_id,
        "start_date": meal_plan.start_date,
        "duration_days": meal_plan.duration_days,
        "status": meal_plan.status,
        "items": [
            {
                "food_id": item.food_id,
                "day_number": item.day_number,
                "meal_time": item.meal_time,
                "quantity_grams": float(item.quantity_grams),
            }
            for item in meal_plan.items
        ],
    }


@router.get("")
def list_meal_plans(
    limit: int = 20,
    offset: int = 0,
    current_user: UserDTO = Depends(get_current_user),
    repo: MealPlanRepository = Depends(get_meal_plan_repository),
):
    """The signed-in user's own plans only."""
    plans = repo.list_for_user(current_user.id, limit=limit, offset=offset)
    return [
        {
            "meal_plan_id": p.id,
            "start_date": p.start_date,
            "duration_days": p.duration_days,
            "status": p.status,
        }
        for p in plans
    ]
