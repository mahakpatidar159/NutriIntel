"""
Abstract repository contracts (ports). The domain layer depends on
these interfaces only — never on SQLAlchemy. Infrastructure provides
the concrete implementation (see infrastructure/db/repositories),
which is wired in via dependency injection at the API layer. This is
what lets the service layer be unit-tested against an in-memory fake
without a database.
"""
from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.food import Food


class FoodRepository(ABC):
    @abstractmethod
    def get_by_id(self, food_id: UUID) -> Food | None: ...

    @abstractmethod
    def get_by_source_ref(self, source: str, source_ref_id: str) -> Food | None:
        """Used by the ingestion pipeline to decide insert vs. update."""
        ...

    @abstractmethod
    def get_by_name(self, name: str) -> Food | None:
        """Exact (case-insensitive) name match — used by knowledge-base
        ETL importers resolving a CSV's food_name column to a Food row.
        Distinct from search_by_name, which is a fuzzy ILIKE search for
        the Foods API and may return multiple partial matches."""
        ...

    @abstractmethod
    def search_by_name(self, query: str, limit: int = 20, offset: int = 0) -> list[Food]: ...

    @abstractmethod
    def list_by_category(self, category_id: UUID, limit: int = 20, offset: int = 0) -> list[Food]: ...

    @abstractmethod
    def add(self, food: Food) -> Food: ...

    @abstractmethod
    def update(self, food: Food) -> Food: ...

    @abstractmethod
    def delete(self, food_id: UUID) -> None: ...
