from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.interaction import Substance


class SubstanceRepository(ABC):
    @abstractmethod
    def get_by_name(self, name: str) -> Substance | None: ...

    @abstractmethod
    def get_by_id(self, substance_id: UUID) -> Substance | None: ...

    @abstractmethod
    def add(self, substance: Substance) -> Substance: ...

    @abstractmethod
    def get_or_create(self, name: str, category: str) -> Substance:
        """Used by interaction ETL: substances (tea tannins, phytates,
        named drugs) are typically first encountered as free text in
        an interaction dataset rather than pre-seeded."""
        ...
