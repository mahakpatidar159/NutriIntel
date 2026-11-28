from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.repositories.blood_report_repository import BloodReportRepository
from app.infrastructure.db.models.blood_report import BloodReport


class SqlAlchemyBloodReportRepository(BloodReportRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, report_id: UUID) -> BloodReport | None:
        return self._session.get(BloodReport, report_id)

    def list_for_user(self, user_id: UUID, limit: int = 20, offset: int = 0) -> list[BloodReport]:
        stmt = (
            select(BloodReport)
            .where(BloodReport.user_id == user_id)
            .order_by(BloodReport.report_date.desc(), BloodReport.created_at.desc())  # same-day reports: newest saved first
            .limit(limit)
            .offset(offset)
        )
        return list(self._session.execute(stmt).scalars().all())

    def add(self, report: BloodReport) -> BloodReport:
        self._session.add(report)
        self._session.flush()
        return report
