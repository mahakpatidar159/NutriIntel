from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.repositories.substance_repository import SubstanceRepository
from app.infrastructure.db.models.interaction import Substance


class SqlAlchemySubstanceRepository(SubstanceRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_name(self, name: str) -> Substance | None:
        stmt = select(Substance).where(func.lower(Substance.name) == name.strip().lower())
        return self._session.execute(stmt).scalars().first()

    def get_by_id(self, substance_id: UUID) -> Substance | None:
        return self._session.get(Substance, substance_id)

    def add(self, substance: Substance) -> Substance:
        self._session.add(substance)
        self._session.flush()
        return substance

    def get_or_create(self, name: str, category: str) -> Substance:
        existing = self.get_by_name(name)
        if existing is not None:
            return existing
        return self.add(Substance(name=name.strip(), category=category))
