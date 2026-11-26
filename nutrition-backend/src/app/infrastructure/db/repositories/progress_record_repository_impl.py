from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.repositories.progress_record_repository import ProgressRecordRepository
from app.infrastructure.db.models.future import ProgressRecord


class SqlAlchemyProgressRecordRepository(ProgressRecordRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, record: ProgressRecord) -> ProgressRecord:
        self._session.add(record)
        self._session.flush()
        return record

    def list_for_user(
        self, user_id: UUID, biomarker_id: UUID | None = None
    ) -> list[ProgressRecord]:
        stmt = select(ProgressRecord).where(ProgressRecord.user_id == user_id)
        if biomarker_id is not None:
            stmt = stmt.where(ProgressRecord.biomarker_id == biomarker_id)
        stmt = stmt.order_by(ProgressRecord.recorded_at.asc())
        return list(self._session.execute(stmt).scalars().all())
