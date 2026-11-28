from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, get_serving_size_service
from app.services.nutrition_intelligence.dto import FoodRecommendation, NutrientPriority
from app.services.serving_size.dto import ServingSizeBreakdown
from app.services.serving_size.service import ServingSizeService

router = APIRouter(
    prefix="/serving-sizes",
    tags=["Serving Size Calculator"],
    dependencies=[Depends(get_current_user)],
)


class CalculateServingsRequest(BaseModel):
    gender: str = Field(pattern="^(male|female)$")
    age_years: int = Field(ge=0, le=130)
    recommendations: list[FoodRecommendation] = Field(
        min_length=1,
        description="Output of GET /recommendations/from-biomarkers or /from-priorities — passed through as-is.",
    )
    nutrient_priorities: list[NutrientPriority] = Field(
        min_length=1,
        description="The same priorities used to generate `recommendations` — only 'increase' entries are sized.",
    )


@router.post("/calculate", response_model=list[ServingSizeBreakdown])
def calculate_servings(
    body: CalculateServingsRequest,
    service: ServingSizeService = Depends(get_serving_size_service),
):
    """
    Converts recommendation-engine output into practical household
    serving sizes. Does not re-rank or re-score foods — takes the
    recommendation engine's ranked list as-is and sizes each
    candidate against RDA targets, capped by Upper Limits, rounded to
    real-world measures from the serving_sizes dataset.
    """
    return service.build_servings(
        recommendations=body.recommendations,
        nutrient_priorities=body.nutrient_priorities,
        gender=body.gender,
        age_years=body.age_years,
    )
