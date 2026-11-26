from uuid import UUID

from app.domain.repositories.food_repository import FoodRepository
from app.domain.repositories.nutrient_repository import FoodNutrientRepository
from app.services.dto import FoodDetailDTO, FoodDTO, NutrientAmountDTO


class FoodNotFoundError(Exception):
    pass


class FoodService:
    """
    Orchestrates FoodRepository + FoodNutrientRepository to answer
    food-catalog queries. Contains no SQL and no framework code —
    only repository interfaces are injected, so this class can be
    unit tested with in-memory fakes.
    """

    def __init__(self, food_repo: FoodRepository, food_nutrient_repo: FoodNutrientRepository) -> None:
        self._food_repo = food_repo
        self._food_nutrient_repo = food_nutrient_repo

    def get_food_detail(self, food_id: UUID) -> FoodDetailDTO:
        food = self._food_repo.get_by_id(food_id)
        if food is None:
            raise FoodNotFoundError(f"Food {food_id} not found")

        nutrient_links = self._food_nutrient_repo.list_for_food(food_id)
        nutrients = [
            NutrientAmountDTO(
                nutrient_id=link.nutrient_id,
                nutrient_name=link.nutrient.name,
                unit=link.nutrient.unit,
                amount_per_100g=float(link.amount_per_100g),
            )
            for link in nutrient_links
        ]
        # Validate only the scalar fields via FoodDTO. Validating `food`
        # straight into FoodDetailDTO makes pydantic read the ORM
        # `food.nutrients` relationship (raw FoodNutrient rows, which have
        # no nutrient_name/unit) as NutrientAmountDTO and raise on every
        # real food — a 500 that fakes without a `.nutrients` attr hid.
        base = FoodDTO.model_validate(food)
        return FoodDetailDTO(**base.model_dump(), nutrients=nutrients)

    def search_foods(self, query: str, limit: int = 20, offset: int = 0) -> list[FoodDTO]:
        foods = self._food_repo.search_by_name(query, limit=limit, offset=offset)
        return [FoodDTO.model_validate(f) for f in foods]

    def list_foods_by_category(self, category_id: UUID, limit: int = 20, offset: int = 0) -> list[FoodDTO]:
        foods = self._food_repo.list_by_category(category_id, limit=limit, offset=offset)
        return [FoodDTO.model_validate(f) for f in foods]