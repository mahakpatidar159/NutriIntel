from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.interaction import NutrientInteraction


class InteractionRepository(ABC):
    @abstractmethod
    def get_interactions_for_nutrient(self, nutrient_id: UUID) -> list[NutrientInteraction]:
        """All known interactions (nutrient-nutrient and
        nutrient-substance/drug) affecting this nutrient's
        absorption/utilization."""
        ...

    @abstractmethod
    def get_interaction_between(
        self, nutrient_id: UUID, other_nutrient_id: UUID
    ) -> NutrientInteraction | None:
        """Direct lookup used when scoring a specific food combination,
        e.g. checking Iron x Vitamin C for one candidate food."""
        ...

    @abstractmethod
    def add(self, interaction: NutrientInteraction) -> NutrientInteraction:
        """Used by the interaction dataset importer."""
        ...
