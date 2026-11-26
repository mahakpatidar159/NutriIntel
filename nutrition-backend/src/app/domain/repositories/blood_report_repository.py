from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.blood_report import BloodReport


class BloodReportRepository(ABC):
    @abstractmethod
    def get_by_id(self, report_id: UUID) -> BloodReport | None: ...

    @abstractmethod
    def list_for_user(self, user_id: UUID, limit: int = 20, offset: int = 0) -> list[BloodReport]: ...

    @abstractmethod
    def add(self, report: BloodReport) -> BloodReport:
        """Persists the report together with its entries (entries are
        expected to already be attached via `report.entries` before
        calling this, mirroring MealPlan/MealPlanItem)."""
        ...
