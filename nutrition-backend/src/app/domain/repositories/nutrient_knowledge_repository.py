from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.nutrient_knowledge import (
    BioavailabilityProfile,
    DeficiencySymptom,
    ExcessSymptom,
    ScientificReference,
)


class NutrientSymptomRepository(ABC):
    @abstractmethod
    def get_deficiency_symptoms(self, nutrient_id: UUID) -> list[DeficiencySymptom]: ...

    @abstractmethod
    def get_excess_symptoms(self, nutrient_id: UUID) -> list[ExcessSymptom]: ...

    @abstractmethod
    def add_deficiency_symptom(self, symptom: DeficiencySymptom) -> DeficiencySymptom:
        """Used by the Deficiency Symptoms dataset importer (#6)."""
        ...

    @abstractmethod
    def add_excess_symptom(self, symptom: ExcessSymptom) -> ExcessSymptom:
        """Used by the Toxicity Symptoms dataset importer (#7)."""
        ...


class BioavailabilityRepository(ABC):
    @abstractmethod
    def get_profiles_for_nutrient(self, nutrient_id: UUID) -> list[BioavailabilityProfile]: ...

    @abstractmethod
    def get_best_match(
        self, nutrient_id: UUID, food_category_id: UUID | None
    ) -> BioavailabilityProfile | None:
        """Prefers a category-specific profile; falls back to the
        nutrient's general (food_category_id IS NULL) profile."""
        ...


class ScientificReferenceRepository(ABC):
    @abstractmethod
    def get_references_for_nutrient(self, nutrient_id: UUID) -> list[ScientificReference]: ...
