from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.infrastructure.db.models.food import Food
from app.infrastructure.db.models.nutrient import FoodNutrient
from app.services.nutrition_intelligence.nutrient_knowledge_service import FoodNutrientLookup


class SqlAlchemyFoodNutrientLookup(FoodNutrientLookup):
    def __init__(self, session: Session) -> None:
        self._session = session

    def top_foods_for_nutrient(self, nutrient_id: UUID, limit: int = 10) -> list[FoodNutrient]:
        stmt = (
            select(FoodNutrient)
            .where(FoodNutrient.nutrient_id == nutrient_id)
            .options(joinedload(FoodNutrient.food).joinedload(Food.category), joinedload(FoodNutrient.nutrient))
            .order_by(FoodNutrient.amount_per_100g.desc())
            .limit(limit)
        )
        return list(self._session.execute(stmt).scalars().all())
