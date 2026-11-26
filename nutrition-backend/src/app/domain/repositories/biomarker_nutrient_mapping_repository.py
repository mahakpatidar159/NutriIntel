from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.biomarker_nutrient_mapping import BiomarkerNutrientMapping


class BiomarkerNutrientMappingRepository(ABC):
    @abstractmethod
    def get_nutrients_for_biomarker(self, biomarker_id: UUID) -> list[BiomarkerNutrientMapping]:
        """One biomarker -> many nutrients (e.g. Albumin -> Protein,
        and also loosely -> Zinc)."""
        ...

    @abstractmethod
    def get_biomarkers_for_nutrient(self, nutrient_id: UUID) -> list[BiomarkerNutrientMapping]:
        """One nutrient -> many biomarkers (e.g. Iron is evidenced by
        both Ferritin and Hemoglobin)."""
        ...

    @abstractmethod
    def add(self, mapping: BiomarkerNutrientMapping) -> BiomarkerNutrientMapping:
        """Used by the Biomarker->Nutrient Mapping dataset importer (#2)."""
        ...
