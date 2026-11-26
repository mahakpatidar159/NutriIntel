from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.repositories.knowledge_registry_repository import (
    KnowledgeImportBatchRepository,
    KnowledgeSourceRepository,
)
from app.infrastructure.db.models.knowledge_registry import KnowledgeImportBatch, KnowledgeSource


class SqlAlchemyKnowledgeSourceRepository(KnowledgeSourceRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, source_id: UUID) -> KnowledgeSource | None:
        return self._session.get(KnowledgeSource, source_id)

    def get_by_dataset_and_version(self, dataset_name: str, version_label: str) -> KnowledgeSource | None:
        stmt = select(KnowledgeSource).where(
            KnowledgeSource.dataset_name == dataset_name, KnowledgeSource.version_label == version_label
        )
        return self._session.execute(stmt).scalars().first()

    def add(self, source: KnowledgeSource) -> KnowledgeSource:
        self._session.add(source)
        self._session.flush()
        return source


class SqlAlchemyKnowledgeImportBatchRepository(KnowledgeImportBatchRepository):
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, batch: KnowledgeImportBatch) -> KnowledgeImportBatch:
        self._session.add(batch)
        self._session.flush()
        return batch

    def update(self, batch: KnowledgeImportBatch) -> KnowledgeImportBatch:
        self._session.merge(batch)
        self._session.flush()
        return batch

    def list_for_source(self, source_id: UUID) -> list[KnowledgeImportBatch]:
        stmt = select(KnowledgeImportBatch).where(KnowledgeImportBatch.knowledge_source_id == source_id)
        return list(self._session.execute(stmt).scalars().all())

    def list_recent(self, limit: int = 50) -> list[KnowledgeImportBatch]:
        stmt = select(KnowledgeImportBatch).order_by(KnowledgeImportBatch.created_at.desc()).limit(limit)
        return list(self._session.execute(stmt).scalars().all())
