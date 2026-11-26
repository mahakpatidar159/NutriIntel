from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.nutrient import FoodNutrient, Nutrient


class NutrientRepository(ABC):
    @abstractmethod
    def get_by_id(self, nutrient_id: UUID) -> Nutrient | None: ...

    @abstractmethod
    def get_by_name(self, name: str) -> Nutrient | None:
        """Used by ingestion to resolve a source's nutrient label
        (e.g. 'Fe', 'Iron, Fe') to the canonical Nutrient row."""
        ...

    @abstractmethod
    def list_all(self, limit: int = 100, offset: int = 0) -> list[Nutrient]: ...

    @abstractmethod
    def add(self, nutrient: Nutrient) -> Nutrient: ...


class FoodNutrientRepository(ABC):
    @abstractmethod
    def upsert(self, food_nutrient: FoodNutrient) -> FoodNutrient:
        """Insert or update the (food_id, nutrient_id) amount — the
        core write operation of the ingestion pipeline."""
        ...

    @abstractmethod
    def list_for_food(self, food_id: UUID) -> list[FoodNutrient]: ...
