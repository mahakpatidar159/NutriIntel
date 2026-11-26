from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.repositories.serving_size_repository import ServingSizeRepository
from app.infrastructure.db.models.nutrient import ServingSize


class SqlAlchemyServingSizeRepository(ServingSizeRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for_food(self, food_id: UUID) -> list[ServingSize]:
        stmt = select(ServingSize).where(ServingSize.food_id == food_id)
        return list(self._session.execute(stmt).scalars().all())

    def add(self, serving_size: ServingSize) -> ServingSize:
        self._session.add(serving_size)
        self._session.flush()
        return serving_size
