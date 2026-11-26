from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.repositories.condition_and_alias_repository import (
    FoodAliasRepository,
    MedicalConditionRepository,
)
from app.infrastructure.db.models.condition_rule import (
    ConditionFoodRule,
    ConditionNutrientRule,
    MedicalCondition,
)
from app.infrastructure.db.models.food_alias import FoodAlias


class SqlAlchemyMedicalConditionRepository(MedicalConditionRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_name(self, name: str) -> MedicalCondition | None:
        stmt = select(MedicalCondition).where(MedicalCondition.name == name)
        return self._session.execute(stmt).scalars().first()

    def add(self, condition: MedicalCondition) -> MedicalCondition:
        self._session.add(condition)
        self._session.flush()
        return condition

    def get_nutrient_rules(self, condition_id: UUID) -> list[ConditionNutrientRule]:
        stmt = select(ConditionNutrientRule).where(ConditionNutrientRule.condition_id == condition_id)
        return list(self._session.execute(stmt).scalars().all())

    def get_food_rules(self, condition_id: UUID) -> list[ConditionFoodRule]:
        stmt = select(ConditionFoodRule).where(ConditionFoodRule.condition_id == condition_id)
        return list(self._session.execute(stmt).scalars().all())

    def add_nutrient_rule(self, rule: ConditionNutrientRule) -> ConditionNutrientRule:
        self._session.add(rule)
        self._session.flush()
        return rule

    def add_food_rule(self, rule: ConditionFoodRule) -> ConditionFoodRule:
        self._session.add(rule)
        self._session.flush()
        return rule


class SqlAlchemyFoodAliasRepository(FoodAliasRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_alias_name(self, alias_name: str) -> FoodAlias | None:
        stmt = select(FoodAlias).where(func.lower(FoodAlias.alias_name) == alias_name.lower())
        return self._session.execute(stmt).scalars().first()

    def list_for_food(self, food_id: UUID) -> list[FoodAlias]:
        stmt = select(FoodAlias).where(FoodAlias.food_id == food_id)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, alias: FoodAlias) -> FoodAlias:
        self._session.add(alias)
        self._session.flush()
        return alias
