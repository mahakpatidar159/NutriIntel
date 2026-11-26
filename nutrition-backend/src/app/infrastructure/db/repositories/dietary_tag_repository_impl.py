from collections import defaultdict
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.repositories.dietary_tag_repository import DietaryTagRepository
from app.infrastructure.db.models.dietary_tag import FoodDietaryTag


class SqlAlchemyDietaryTagRepository(DietaryTagRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_tags_for_food(self, food_id: UUID) -> list[FoodDietaryTag]:
        stmt = select(FoodDietaryTag).where(FoodDietaryTag.food_id == food_id)
        return list(self._session.execute(stmt).scalars().all())

    def get_tags_for_foods(self, food_ids: list[UUID]) -> dict[UUID, list[FoodDietaryTag]]:
        if not food_ids:
            return {}
        stmt = select(FoodDietaryTag).where(FoodDietaryTag.food_id.in_(food_ids))
        rows = self._session.execute(stmt).scalars().all()
        grouped: dict[UUID, list[FoodDietaryTag]] = defaultdict(list)
        for row in rows:
            grouped[row.food_id].append(row)
        return dict(grouped)
