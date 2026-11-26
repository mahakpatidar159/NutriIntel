from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.nutrient import ServingSize


class ServingSizeRepository(ABC):
    @abstractmethod
    def list_for_food(self, food_id: UUID) -> list[ServingSize]: ...

    @abstractmethod
    def add(self, serving_size: ServingSize) -> ServingSize: ...
