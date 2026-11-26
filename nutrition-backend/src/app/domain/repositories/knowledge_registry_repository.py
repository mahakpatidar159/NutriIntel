from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.knowledge_registry import KnowledgeImportBatch, KnowledgeSource


class KnowledgeSourceRepository(ABC):
    @abstractmethod
    def get_by_id(self, source_id: UUID) -> KnowledgeSource | None: ...

    @abstractmethod
    def get_by_dataset_and_version(self, dataset_name: str, version_label: str) -> KnowledgeSource | None:
        """Used by every ETL importer at the start of a run to find-or-create
        the KnowledgeSource row for the file being imported."""
        ...

    @abstractmethod
    def add(self, source: KnowledgeSource) -> KnowledgeSource: ...


class KnowledgeImportBatchRepository(ABC):
    @abstractmethod
    def add(self, batch: KnowledgeImportBatch) -> KnowledgeImportBatch: ...

    @abstractmethod
    def update(self, batch: KnowledgeImportBatch) -> KnowledgeImportBatch:
        """Called at the end of an ETL run to record final row counts/status."""
        ...

    @abstractmethod
    def list_for_source(self, source_id: UUID) -> list[KnowledgeImportBatch]: ...

    @abstractmethod
    def list_recent(self, limit: int = 50) -> list[KnowledgeImportBatch]:
        """Newest first. Lets an operator see what each import actually
        did — ingestion endpoints return 202-style 'accepted' immediately
        and run in the background, so this is the only status surface."""
        ...
