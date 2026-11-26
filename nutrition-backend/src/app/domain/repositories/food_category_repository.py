from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.food import FoodCategory


class FoodCategoryRepository(ABC):
    @abstractmethod
    def get_by_name(self, name: str) -> FoodCategory | None: ...

    @abstractmethod
    def get_by_id(self, category_id: UUID) -> FoodCategory | None: ...

    @abstractmethod
    def add(self, category: FoodCategory) -> FoodCategory: ...

    @abstractmethod
    def get_or_create(self, name: str) -> FoodCategory:
        """Used by food-composition ETL: category names come from
        source data (e.g. IFCT's 'Food Group' column) and should be
        created on first sight rather than requiring a separate
        pre-seeding step, since the category catalog is effectively
        defined by whichever source datasets are imported."""
        ...
