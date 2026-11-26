from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.repositories.meal_plan_repository import MealPlanRepository
from app.infrastructure.db.models.future import MealPlan


class SqlAlchemyMealPlanRepository(MealPlanRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, meal_plan_id: UUID) -> MealPlan | None:
        return self._session.get(MealPlan, meal_plan_id)

    def list_for_user(self, user_id: UUID, limit: int = 20, offset: int = 0) -> list[MealPlan]:
        stmt = (
            select(MealPlan)
            .where(MealPlan.user_id == user_id)
            .order_by(MealPlan.start_date.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, meal_plan: MealPlan) -> MealPlan:
        self._session.add(meal_plan)
        self._session.flush()
        return meal_plan
