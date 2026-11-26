from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.future import ProgressRecord


class ProgressRecordRepository(ABC):
    @abstractmethod
    def add(self, record: ProgressRecord) -> ProgressRecord: ...

    @abstractmethod
    def list_for_user(
        self, user_id: UUID, biomarker_id: UUID | None = None
    ) -> list[ProgressRecord]:
        """Returns every tracked data point for the user, oldest first
        (chronological order), optionally narrowed to a single
        biomarker. Ordering is the repository's job so trend
        computation in the service layer never has to re-sort."""
        ...
