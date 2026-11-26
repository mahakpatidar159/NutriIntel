from abc import ABC, abstractmethod
from uuid import UUID

from app.infrastructure.db.models.biomarker import (
    BloodBiomarker,
    RecommendedDailyAllowance,
    ReferenceRange,
    UpperLimit,
)


class BiomarkerRepository(ABC):
    @abstractmethod
    def get_by_id(self, biomarker_id: UUID) -> BloodBiomarker | None: ...

    @abstractmethod
    def get_by_name(self, name: str) -> BloodBiomarker | None: ...

    @abstractmethod
    def list_all(self) -> list[BloodBiomarker]: ...

    @abstractmethod
    def add(self, biomarker: BloodBiomarker) -> BloodBiomarker:
        """Used by the Biomarker Catalog importer — the only path that
        creates BloodBiomarker rows."""
        ...

    @abstractmethod
    def get_reference_range(
        self, biomarker_id: UUID, gender: str, age_years: int
    ) -> ReferenceRange | None:
        """Resolves the single applicable range for a demographic —
        the lookup the classification logic depends on."""
        ...

    @abstractmethod
    def add_reference_range(self, reference_range: ReferenceRange) -> ReferenceRange:
        """Used by the Reference Ranges dataset importer (#1)."""
        ...


class RDARepository(ABC):
    @abstractmethod
    def get_for_nutrient(
        self, nutrient_id: UUID, gender: str, age_years: int, life_stage: str | None = None
    ) -> RecommendedDailyAllowance | None: ...

    @abstractmethod
    def add(self, rda: RecommendedDailyAllowance) -> RecommendedDailyAllowance:
        """Used by the RDA dataset importer."""
        ...


class UpperLimitRepository(ABC):
    @abstractmethod
    def get_for_nutrient(
        self, nutrient_id: UUID, gender: str, age_years: int
    ) -> UpperLimit | None: ...

    @abstractmethod
    def add(self, upper_limit: UpperLimit) -> UpperLimit:
        """Used by the Upper Limit dataset importer."""
        ...
