from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_nutrient_repository
from app.infrastructure.db.repositories.nutrient_repository_impl import SqlAlchemyNutrientRepository
from app.services.dto import NutrientDTO

router = APIRouter(prefix="/nutrients", tags=["Nutrients"])


@router.get("", response_model=list[NutrientDTO])
def list_nutrients(
    limit: int = Query(100, le=200),
    offset: int = 0,
    repo: SqlAlchemyNutrientRepository = Depends(get_nutrient_repository),
):
    return repo.list_all(limit=limit, offset=offset)


@router.get("/{nutrient_id}", response_model=NutrientDTO)
def get_nutrient(nutrient_id: UUID, repo: SqlAlchemyNutrientRepository = Depends(get_nutrient_repository)):
    nutrient = repo.get_by_id(nutrient_id)
    if nutrient is None:
        raise HTTPException(status_code=404, detail="Nutrient not found")
    return nutrient
