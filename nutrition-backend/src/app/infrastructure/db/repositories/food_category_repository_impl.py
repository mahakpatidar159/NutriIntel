from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.repositories.food_category_repository import FoodCategoryRepository
from app.infrastructure.db.models.food import FoodCategory


class SqlAlchemyFoodCategoryRepository(FoodCategoryRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_name(self, name: str) -> FoodCategory | None:
        stmt = select(FoodCategory).where(func.lower(FoodCategory.name) == name.strip().lower())
        return self._session.execute(stmt).scalars().first()

    def get_by_id(self, category_id: UUID) -> FoodCategory | None:
        return self._session.get(FoodCategory, category_id)

    def add(self, category: FoodCategory) -> FoodCategory:
        self._session.add(category)
        self._session.flush()
        return category

    def get_or_create(self, name: str) -> FoodCategory:
        existing = self.get_by_name(name)
        if existing is not None:
            return existing
        return self.add(FoodCategory(name=name.strip()))
