from uuid import UUID

from app.domain.repositories.reference_data_repository import BiomarkerRepository
from app.services.dto import BiomarkerClassificationDTO, BiomarkerDTO


class BiomarkerNotFoundError(Exception):
    pass


class ReferenceRangeNotFoundError(Exception):
    pass


class BiomarkerService:
    """
    Interprets a single reported biomarker value against the
    demographic-appropriate ReferenceRange row. This is pure
    interpretation against externally-sourced thresholds — it never
    diagnoses a condition, only classifies a number against a range,
    consistent with the platform's non-diagnostic scope.
    """

    def __init__(self, biomarker_repo: BiomarkerRepository) -> None:
        self._biomarker_repo = biomarker_repo

    def list_biomarkers(self) -> list[BiomarkerDTO]:
        """The whole biomarker catalog, by name. Lets a client offer a pick-list
        instead of making people paste biomarker UUIDs."""
        return [BiomarkerDTO.model_validate(b) for b in self._biomarker_repo.list_all()]

    def classify_value(
        self, biomarker_id: UUID, value: float, gender: str, age_years: int
    ) -> BiomarkerClassificationDTO:
        biomarker = self._biomarker_repo.get_by_id(biomarker_id)
        if biomarker is None:
            raise BiomarkerNotFoundError(f"Biomarker {biomarker_id} not found")

        ref_range = self._biomarker_repo.get_reference_range(biomarker_id, gender, age_years)
        if ref_range is None:
            raise ReferenceRangeNotFoundError(
                f"No reference range for biomarker {biomarker_id} "
                f"(gender={gender}, age={age_years})"
            )

        status = self._determine_status(value, ref_range)

        return BiomarkerClassificationDTO(
            biomarker_id=biomarker.id,
            biomarker_name=biomarker.name,
            reported_value=value,
            unit=biomarker.unit,
            low_threshold=float(ref_range.low_threshold),
            high_threshold=float(ref_range.high_threshold),
            status=status,
        )

    @staticmethod
    def _determine_status(value: float, ref_range) -> str:
        if ref_range.severely_low_threshold is not None and value < float(ref_range.severely_low_threshold):
            return "severely_low"
        if value < float(ref_range.low_threshold):
            return "low"
        if value > float(ref_range.high_threshold):
            return "high"
        # Borderline band: within 5% of either threshold. This margin
        # is a placeholder policy value, not a hardcoded nutrition
        # fact — it should move to Settings/config once product
        # defines the exact clinical borderline rule.
        span = float(ref_range.high_threshold) - float(ref_range.low_threshold)
        borderline_margin = span * 0.05
        if value <= float(ref_range.low_threshold) + borderline_margin:
            return "borderline"
        return "normal"
