from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.condition_rule import (
    ConditionFoodRule,
    ConditionNutrientRule,
    MedicalCondition,
)
from app.infrastructure.db.models.food_alias import FoodAlias


class MedicalConditionRepository(ABC):
    @abstractmethod
    def get_by_name(self, name: str) -> MedicalCondition | None: ...

    @abstractmethod
    def add(self, condition: MedicalCondition) -> MedicalCondition: ...

    @abstractmethod
    def get_nutrient_rules(self, condition_id: UUID) -> list[ConditionNutrientRule]: ...

    @abstractmethod
    def get_food_rules(self, condition_id: UUID) -> list[ConditionFoodRule]: ...

    @abstractmethod
    def add_nutrient_rule(self, rule: ConditionNutrientRule) -> ConditionNutrientRule: ...

    @abstractmethod
    def add_food_rule(self, rule: ConditionFoodRule) -> ConditionFoodRule: ...


class FoodAliasRepository(ABC):
    @abstractmethod
    def get_by_alias_name(self, alias_name: str) -> FoodAlias | None:
        """Case-insensitive lookup — the primary use case is resolving
        an incoming source dataset's food name to a canonical Food."""
        ...

    @abstractmethod
    def list_for_food(self, food_id: UUID) -> list[FoodAlias]: ...

    @abstractmethod
    def add(self, alias: FoodAlias) -> FoodAlias: ...
