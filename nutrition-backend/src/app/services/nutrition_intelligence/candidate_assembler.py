"""
Builds ranking-ready FoodCandidate DTOs from the repository layer.
Kept separate from the orchestrator (SRP) — "how do we fetch and
shape candidate data" is a distinct concern from "how do we run the
recommendation workflow", and this is the piece most likely to grow
(e.g. category/search filters, pagination) independent of the rest.
"""
from uuid import UUID

from app.domain.repositories.dietary_tag_repository import DietaryTagRepository
from app.domain.repositories.food_repository import FoodRepository
from app.domain.repositories.nutrient_repository import FoodNutrientRepository
from app.services.nutrition_intelligence.dto import DietaryTagInfo, FoodCandidate


class CandidateAssembler:
    def __init__(
        self,
        food_repo: FoodRepository,
        food_nutrient_repo: FoodNutrientRepository,
        dietary_tag_repo: DietaryTagRepository,
    ) -> None:
        self._food_repo = food_repo
        self._food_nutrient_repo = food_nutrient_repo
        self._dietary_tag_repo = dietary_tag_repo

    def assemble_by_ids(self, food_ids: list[UUID]) -> list[FoodCandidate]:
        tags_by_food = self._dietary_tag_repo.get_tags_for_foods(food_ids)
        candidates: list[FoodCandidate] = []
        for food_id in food_ids:
            food = self._food_repo.get_by_id(food_id)
            if food is None:
                continue
            nutrient_links = self._food_nutrient_repo.list_for_food(food_id)
            tags = tags_by_food.get(food_id, [])
            candidates.append(
                FoodCandidate(
                    food_id=food.id,
                    name=food.name,
                    category_id=food.category_id,
                    nutrient_amounts={link.nutrient_id: float(link.amount_per_100g) for link in nutrient_links},
                    dietary_tags=[
                        DietaryTagInfo(name=t.tag.name, category=t.tag.category, presence=t.presence)
                        for t in tags
                    ],
                )
            )
        return candidates

    def assemble_by_category(self, category_id: UUID, limit: int = 100) -> list[FoodCandidate]:
        foods = self._food_repo.list_by_category(category_id, limit=limit)
        return self.assemble_by_ids([f.id for f in foods])
