from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.repositories.food_repository import FoodRepository
from app.infrastructure.db.models.food import Food


class SqlAlchemyFoodRepository(FoodRepository):
    """Infrastructure adapter — translates the FoodRepository port
    into SQLAlchemy Core/ORM calls. Receives its Session via
    constructor injection; never creates one itself."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, food_id: UUID) -> Food | None:
        return self._session.get(Food, food_id)

    def get_by_source_ref(self, source: str, source_ref_id: str) -> Food | None:
        stmt = select(Food).where(Food.source == source, Food.source_ref_id == source_ref_id)
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_name(self, name: str) -> Food | None:
        stmt = select(Food).where(func.lower(Food.name) == name.strip().lower())
        return self._session.execute(stmt).scalars().first()

    def search_by_name(self, query: str, limit: int = 20, offset: int = 0) -> list[Food]:
        stmt = (
            select(Food)
            .where(Food.name.ilike(f"%{query}%"))
            .order_by(Food.name)
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def list_by_category(self, category_id: UUID, limit: int = 20, offset: int = 0) -> list[Food]:
        stmt = (
            select(Food)
            .where(Food.category_id == category_id)
            .order_by(Food.name)
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, food: Food) -> Food:
        self._session.add(food)
        self._session.flush()
        return food

    def update(self, food: Food) -> Food:
        self._session.merge(food)
        self._session.flush()
        return food

    def delete(self, food_id: UUID) -> None:
        food = self.get_by_id(food_id)
        if food is not None:
            self._session.delete(food)
            self._session.flush()
