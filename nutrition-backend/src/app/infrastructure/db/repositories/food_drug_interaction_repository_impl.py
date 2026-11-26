from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.domain.repositories.food_drug_interaction_repository import (
    DrugFoodInteractionRepository,
    FoodInteractionRepository,
)
from app.infrastructure.db.models.drug_food_interaction import DrugFoodInteraction
from app.infrastructure.db.models.food_interaction import FoodInteraction


class SqlAlchemyFoodInteractionRepository(FoodInteractionRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_interactions_for_food(self, food_id: UUID) -> list[FoodInteraction]:
        stmt = select(FoodInteraction).where(
            or_(FoodInteraction.food_id == food_id, FoodInteraction.interacting_food_id == food_id)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, interaction: FoodInteraction) -> FoodInteraction:
        self._session.add(interaction)
        self._session.flush()
        return interaction


class SqlAlchemyDrugFoodInteractionRepository(DrugFoodInteractionRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_interactions_for_drug(self, drug_substance_id: UUID) -> list[DrugFoodInteraction]:
        stmt = select(DrugFoodInteraction).where(DrugFoodInteraction.drug_substance_id == drug_substance_id)
        return list(self._session.execute(stmt).scalars().all())

    def get_interactions_for_nutrient(self, nutrient_id: UUID) -> list[DrugFoodInteraction]:
        stmt = select(DrugFoodInteraction).where(DrugFoodInteraction.nutrient_id == nutrient_id)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, interaction: DrugFoodInteraction) -> DrugFoodInteraction:
        self._session.add(interaction)
        self._session.flush()
        return interaction
