from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.domain.repositories.nutrient_repository import (
    FoodNutrientRepository,
    NutrientRepository,
)
from app.infrastructure.db.models.nutrient import FoodNutrient, Nutrient


class SqlAlchemyNutrientRepository(NutrientRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, nutrient_id: UUID) -> Nutrient | None:
        return self._session.get(Nutrient, nutrient_id)

    def get_by_name(self, name: str) -> Nutrient | None:
        stmt = select(Nutrient).where(Nutrient.name == name)
        return self._session.execute(stmt).scalar_one_or_none()

    def list_all(self, limit: int = 100, offset: int = 0) -> list[Nutrient]:
        stmt = select(Nutrient).order_by(Nutrient.name).limit(limit).offset(offset)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, nutrient: Nutrient) -> Nutrient:
        self._session.add(nutrient)
        self._session.flush()
        return nutrient


class SqlAlchemyFoodNutrientRepository(FoodNutrientRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert(self, food_nutrient: FoodNutrient) -> FoodNutrient:
        # ON CONFLICT DO UPDATE on the (food_id, nutrient_id) unique
        # constraint — makes re-running an ingestion job idempotent.
        stmt = (
            pg_insert(FoodNutrient)
            .values(
                food_id=food_nutrient.food_id,
                nutrient_id=food_nutrient.nutrient_id,
                amount_per_100g=food_nutrient.amount_per_100g,
                source=food_nutrient.source,
            )
            .on_conflict_do_update(
                constraint="uq_food_nutrient",
                set_={
                    "amount_per_100g": food_nutrient.amount_per_100g,
                    "source": food_nutrient.source,
                },
            )
            .returning(FoodNutrient)
        )
        result = self._session.execute(stmt).scalar_one()
        self._session.flush()
        return result

    def list_for_food(self, food_id: UUID) -> list[FoodNutrient]:
        stmt = select(FoodNutrient).where(FoodNutrient.food_id == food_id)
        return list(self._session.execute(stmt).scalars().all())
