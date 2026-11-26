from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.drug_food_interaction import DrugFoodInteraction
from app.infrastructure.db.models.food_interaction import FoodInteraction


class FoodInteractionRepository(ABC):
    @abstractmethod
    def get_interactions_for_food(self, food_id: UUID) -> list[FoodInteraction]: ...

    @abstractmethod
    def add(self, interaction: FoodInteraction) -> FoodInteraction: ...


class DrugFoodInteractionRepository(ABC):
    @abstractmethod
    def get_interactions_for_drug(self, drug_substance_id: UUID) -> list[DrugFoodInteraction]: ...

    @abstractmethod
    def get_interactions_for_nutrient(self, nutrient_id: UUID) -> list[DrugFoodInteraction]:
        """Used by the ranking layer's future drug-interaction safety
        check: 'does this candidate food's nutrient content interact
        with a drug the user is taking'."""
        ...

    @abstractmethod
    def add(self, interaction: DrugFoodInteraction) -> DrugFoodInteraction: ...
