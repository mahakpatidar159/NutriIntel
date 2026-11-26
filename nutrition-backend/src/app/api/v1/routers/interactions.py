from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.deps import get_interaction_service
from app.services.nutrition_intelligence.dto import InteractionDTO
from app.services.nutrition_intelligence.interaction_service import InteractionService

router = APIRouter(prefix="/interactions", tags=["Interactions"])


@router.get("/nutrients/{nutrient_id}", response_model=list[InteractionDTO])
def get_nutrient_interactions(
    nutrient_id: UUID,
    service: InteractionService = Depends(get_interaction_service),
):
    """All known synergistic/antagonistic interactions (nutrient-nutrient
    and nutrient-substance/drug) affecting this nutrient."""
    return service.get_interactions_for_nutrient(nutrient_id)
