from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, get_recommendation_service
from app.services.nutrition_intelligence.dto import (
    BiomarkerReading,
    FoodRecommendation,
    UserNutritionContext,
)
from app.services.nutrition_intelligence.recommendation_service import NutritionRecommendationService

# Stores nothing, but the request carries health context (allergies, pregnancy,
# conditions), so it requires a login like every other user-facing route.
router = APIRouter(
    prefix="/recommendations",
    tags=["Nutrition Intelligence"],
    dependencies=[Depends(get_current_user)],
)


class RecommendFromBiomarkersRequest(BaseModel):
    readings: list[BiomarkerReading]
    gender: str = Field(pattern="^(male|female)$")
    age_years: int = Field(ge=0, le=130)
    candidate_food_ids: list[UUID] = Field(
        default_factory=list,
        description="Optional. Foods to rank. Leave empty and the engine chooses meal foods "
        "rich in the nutrients you need (spices/sugars excluded); your diet type and allergens "
        "are applied either way.",
    )
    context: UserNutritionContext | None = Field(
        default=None,
        description="Optional overrides: allergies, pregnancy status, "
        "preferences, religious/lifestyle restrictions. Merged with "
        "nutrient priorities derived from the biomarker readings.",
    )
    top_n: int = Field(default=20, le=100)


@router.post("/from-biomarkers", response_model=list[FoodRecommendation])
def recommend_from_biomarkers(
    body: RecommendFromBiomarkersRequest,
    service: NutritionRecommendationService = Depends(get_recommendation_service),
):
    """
    Full pipeline (tasks 1-7): interpret biomarker readings -> map to
    nutrient signals -> rank candidate foods (safety filters + rule-based
    scoring) -> attach explanations -> attach confidence scores.
    """
    return service.recommend_from_biomarkers(
        readings=body.readings,
        gender=body.gender,
        age_years=body.age_years,
        candidate_food_ids=body.candidate_food_ids,
        context_overrides=body.context,
        top_n=body.top_n,
    )


class RecommendWithPrioritiesRequest(BaseModel):
    context: UserNutritionContext
    candidate_food_ids: list[UUID] = Field(default_factory=list, description="Optional; empty = choose for me.")
    top_n: int = Field(default=20, le=100)


@router.post("/from-priorities", response_model=list[FoodRecommendation])
def recommend_with_explicit_priorities(
    body: RecommendWithPrioritiesRequest,
    service: NutritionRecommendationService = Depends(get_recommendation_service),
):
    """Same ranking pipeline, for callers that already know which
    nutrients to target (e.g. re-ranking after the user tweaks
    preferences) without re-running biomarker interpretation."""
    return service.recommend_with_explicit_priorities(
        context=body.context, candidate_food_ids=body.candidate_food_ids, top_n=body.top_n
    )
