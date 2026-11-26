from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.dietary_tag import FoodDietaryTag


class DietaryTagRepository(ABC):
    @abstractmethod
    def get_tags_for_food(self, food_id: UUID) -> list[FoodDietaryTag]: ...

    @abstractmethod
    def get_tags_for_foods(self, food_ids: list[UUID]) -> dict[UUID, list[FoodDietaryTag]]:
        """Batch variant — the Food Ranking Engine's safety-filter
        stage needs tags for an entire candidate set at once rather
        than one query per food."""
        ...
