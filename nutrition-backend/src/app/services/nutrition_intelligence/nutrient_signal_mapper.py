"""
Task 2: Biomarker -> Nutrient mapping, applied.

Turns a list of abnormal BiomarkerClassificationDTOs into aggregated
NutrientSignals by consulting BiomarkerNutrientMappingRepository.
Handles both directions of the many-to-many relationship:

  - one biomarker implicating several nutrients (Albumin -> Protein
    and, more weakly, general malnutrition markers)
  - several biomarkers implicating the same nutrient (Ferritin AND
    Hemoglobin both -> Iron), whose signals are aggregated rather
    than overwriting each other
"""
from collections import defaultdict
from uuid import UUID

from app.domain.repositories.biomarker_nutrient_mapping_repository import (
    BiomarkerNutrientMappingRepository,
)
from app.services.dto import BiomarkerClassificationDTO
from app.services.nutrition_intelligence.dto import NutrientSignal


class NutrientSignalMapper:
    def __init__(self, mapping_repo: BiomarkerNutrientMappingRepository) -> None:
        self._mapping_repo = mapping_repo

    def map_to_nutrient_signals(
        self, abnormal_classifications: list[BiomarkerClassificationDTO]
    ) -> list[NutrientSignal]:
        # nutrient_id -> accumulator
        accum: dict[UUID, dict] = defaultdict(
            lambda: {"name": "", "deficiency_strength": 0.0, "excess_strength": 0.0, "sources": []}
        )

        for classification in abnormal_classifications:
            mappings = self._mapping_repo.get_nutrients_for_biomarker(classification.biomarker_id)
            for mapping in mappings:
                implied_signal = self._resolve_signal_direction(classification.status, mapping.direction)
                if implied_signal is None:
                    continue

                bucket = accum[mapping.nutrient_id]
                bucket["name"] = mapping.nutrient.name
                weight = float(mapping.inference_strength)
                if implied_signal == "deficiency":
                    bucket["deficiency_strength"] = max(bucket["deficiency_strength"], weight)
                else:
                    bucket["excess_strength"] = max(bucket["excess_strength"], weight)
                bucket["sources"].append(classification.biomarker_name)

        signals: list[NutrientSignal] = []
        for nutrient_id, bucket in accum.items():
            if bucket["deficiency_strength"] >= bucket["excess_strength"] and bucket["deficiency_strength"] > 0:
                signals.append(
                    NutrientSignal(
                        nutrient_id=nutrient_id,
                        nutrient_name=bucket["name"],
                        signal="deficiency",
                        strength=bucket["deficiency_strength"],
                        contributing_biomarkers=bucket["sources"],
                    )
                )
            elif bucket["excess_strength"] > 0:
                signals.append(
                    NutrientSignal(
                        nutrient_id=nutrient_id,
                        nutrient_name=bucket["name"],
                        signal="excess",
                        strength=bucket["excess_strength"],
                        contributing_biomarkers=bucket["sources"],
                    )
                )
        return signals

    @staticmethod
    def _resolve_signal_direction(biomarker_status: str, mapping_direction: str) -> str | None:
        """
        Combines the biomarker's classification (low/severely_low/high)
        with the mapping's declared direction to decide whether this
        implies a nutrient deficiency or excess signal.
        """
        is_low = biomarker_status in ("low", "severely_low")
        is_high = biomarker_status == "high"

        if mapping_direction == "low_indicates_deficiency" and is_low:
            return "deficiency"
        if mapping_direction == "high_indicates_excess" and is_high:
            return "excess"
        if mapping_direction == "bidirectional":
            if is_low:
                return "deficiency"
            if is_high:
                return "excess"
        return None
