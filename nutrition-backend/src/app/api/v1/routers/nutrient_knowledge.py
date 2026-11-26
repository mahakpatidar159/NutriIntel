from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_nutrient_knowledge_service
from app.services.nutrition_intelligence.dto import NutrientProfileDTO
from app.services.nutrition_intelligence.nutrient_knowledge_service import (
    NutrientKnowledgeService,
    NutrientNotFoundError,
)

router = APIRouter(prefix="/nutrients", tags=["Nutrient Knowledge Base"])


@router.get("/{nutrient_id}/profile", response_model=NutrientProfileDTO)
def get_nutrient_profile(
    nutrient_id: UUID,
    gender: str = Query(..., pattern="^(male|female)$"),
    age_years: int = Query(..., ge=0, le=130),
    service: NutrientKnowledgeService = Depends(get_nutrient_knowledge_service),
):
    """Full knowledge-base profile: RDA, UL, deficiency/excess
    symptoms, bioavailability, top food sources, references."""
    try:
        return service.get_profile(nutrient_id, gender, age_years)
    except NutrientNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
