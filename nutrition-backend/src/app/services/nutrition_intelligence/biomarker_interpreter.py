"""
Task 1: Biomarker Interpreter.

Thin wrapper around the existing BiomarkerService (built in the
backend-foundation phase) that interprets a *batch* of readings
instead of one at a time. Classification logic itself is not
duplicated here — this module composes the existing service so
there is exactly one place that decides Normal/Borderline/Low/
Severely Low, per the Single Responsibility Principle.

Non-diagnostic by construction: the return type only ever carries a
range-comparison label and the numbers behind it. Nothing here infers
or names a medical condition.
"""
from app.services.biomarker_service import BiomarkerService
from app.services.dto import BiomarkerClassificationDTO
from app.services.nutrition_intelligence.dto import BiomarkerReading


class BiomarkerInterpreter:
    def __init__(self, biomarker_service: BiomarkerService) -> None:
        self._biomarker_service = biomarker_service

    def interpret_batch(
        self, readings: list[BiomarkerReading], gender: str, age_years: int
    ) -> list[BiomarkerClassificationDTO]:
        results: list[BiomarkerClassificationDTO] = []
        for reading in readings:
            classification = self._biomarker_service.classify_value(
                reading.biomarker_id, reading.value, gender, age_years
            )
            results.append(classification)
        return results

    @staticmethod
    def filter_abnormal(
        classifications: list[BiomarkerClassificationDTO],
    ) -> list[BiomarkerClassificationDTO]:
        """Everything that isn't 'normal' — the input to nutrient
        signal mapping (see nutrient_signal_mapper.py)."""
        return [c for c in classifications if c.status != "normal"]
