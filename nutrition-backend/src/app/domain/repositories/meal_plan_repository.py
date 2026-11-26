from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.future import MealPlan


class MealPlanRepository(ABC):
    @abstractmethod
    def get_by_id(self, meal_plan_id: UUID) -> MealPlan | None: ...

    @abstractmethod
    def list_for_user(self, user_id: UUID, limit: int = 20, offset: int = 0) -> list[MealPlan]: ...

    @abstractmethod
    def add(self, meal_plan: MealPlan) -> MealPlan:
        """Persists the plan together with its items (items are
        expected to already be attached via `meal_plan.items` before
        calling this, mirroring MealPlan/MealPlanItem's existing
        cascade relationship — same pattern as BloodReport)."""
        ...
