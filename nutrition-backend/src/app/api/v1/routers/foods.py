from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_food_service
from app.services.dto import FoodDetailDTO, FoodDTO
from app.services.food_service import FoodNotFoundError, FoodService

router = APIRouter(prefix="/foods", tags=["Foods"])


@router.get("", response_model=list[FoodDTO])
def search_foods(
    q: str = Query(..., min_length=2, description="Food name search term"),
    limit: int = Query(20, le=100),
    offset: int = 0,
    service: FoodService = Depends(get_food_service),
):
    return service.search_foods(q, limit=limit, offset=offset)


@router.get("/{food_id}", response_model=FoodDetailDTO)
def get_food(food_id: UUID, service: FoodService = Depends(get_food_service)):
    try:
        return service.get_food_detail(food_id)
    except FoodNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/category/{category_id}", response_model=list[FoodDTO])
def list_foods_by_category(
    category_id: UUID,
    limit: int = Query(20, le=100),
    offset: int = 0,
    service: FoodService = Depends(get_food_service),
):
    return service.list_foods_by_category(category_id, limit=limit, offset=offset)
