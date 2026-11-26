"""
Phase 2 — Blood Report Processing service.

Takes a structured blood report submission (name/value/unit per
biomarker — no OCR/document parsing here, that's a separate concern
if ever added) and:

  1. resolves each raw biomarker name against the BloodBiomarker
     catalog (exact match, then a case-insensitive fallback — never
     fuzzy/guessed matching, consistent with this project's stance
     elsewhere, e.g. the food-alias importer),
  2. validates the reported unit against the catalog's unit for that
     biomarker (no automatic unit conversion — a wrong guessed
     conversion factor is worse than surfacing the mismatch),
  3. persists the report and every entry (including failed ones, so
     nothing silently vanishes), and
  4. reuses the existing Nutrition Intelligence Layer (BiomarkerInterpreter
     + NutrientSignalMapper) to classify and map only the entries that
     resolved cleanly — classification logic is NOT duplicated here.
"""
from datetime import date
from uuid import UUID

from app.domain.repositories.blood_report_repository import BloodReportRepository
from app.domain.repositories.reference_data_repository import BiomarkerRepository
from app.infrastructure.db.models.blood_report import BloodReport, BloodReportEntry
from app.services.blood_report_dto import (
    BloodReportEntryResultDTO,
    BloodReportProcessingResultDTO,
    RawBiomarkerEntryDTO,
)
from app.services.nutrition_intelligence.biomarker_interpreter import BiomarkerInterpreter
from app.services.nutrition_intelligence.dto import BiomarkerReading
from app.services.nutrition_intelligence.nutrient_signal_mapper import NutrientSignalMapper


class BloodReportProcessingService:
    def __init__(
        self,
        biomarker_repo: BiomarkerRepository,
        blood_report_repo: BloodReportRepository,
        biomarker_interpreter: BiomarkerInterpreter,
        signal_mapper: NutrientSignalMapper,
    ) -> None:
        self._biomarker_repo = biomarker_repo
        self._blood_report_repo = blood_report_repo
        self._interpreter = biomarker_interpreter
        self._signal_mapper = signal_mapper

    def process_report(
        self,
        user_id: UUID,
        gender: str,
        age_years: int,
        report_date: date,
        entries: list[RawBiomarkerEntryDTO],
        source_label: str | None = None,
        notes: str | None = None,
    ) -> BloodReportProcessingResultDTO:
        entry_models: list[BloodReportEntry] = []
        readings: list[BiomarkerReading] = []

        for raw in entries:
            entry_models.append(self._resolve_entry(raw, readings))

        report = BloodReport(
            user_id=user_id, report_date=report_date, source_label=source_label, notes=notes
        )
        report.entries = entry_models
        saved_report = self._blood_report_repo.add(report)

        classifications = (
            self._interpreter.interpret_batch(readings, gender, age_years) if readings else []
        )
        abnormal = self._interpreter.filter_abnormal(classifications)
        signals = self._signal_mapper.map_to_nutrient_signals(abnormal) if abnormal else []

        return BloodReportProcessingResultDTO(
            blood_report_id=saved_report.id,
            report_date=saved_report.report_date,
            entries=[BloodReportEntryResultDTO.model_validate(e) for e in saved_report.entries],
            classifications=classifications,
            nutrient_signals=signals,
        )

    def get_report(
        self, report_id: UUID, gender: str, age_years: int
    ) -> BloodReportProcessingResultDTO | None:
        """Re-fetches a persisted report and recomputes its
        classification/signals on demand. Classification is
        demographic-dependent (gender/age) and, like BiomarkerService
        elsewhere in this codebase, is never itself persisted — only
        the raw entries and their resolution status are stored."""
        report = self._blood_report_repo.get_by_id(report_id)
        if report is None:
            return None

        readings = [
            BiomarkerReading(biomarker_id=e.biomarker_id, value=float(e.raw_value))
            for e in report.entries
            if e.status == "resolved"
        ]
        classifications = self._interpreter.interpret_batch(readings, gender, age_years) if readings else []
        abnormal = self._interpreter.filter_abnormal(classifications)
        signals = self._signal_mapper.map_to_nutrient_signals(abnormal) if abnormal else []

        return BloodReportProcessingResultDTO(
            blood_report_id=report.id,
            report_date=report.report_date,
            entries=[BloodReportEntryResultDTO.model_validate(e) for e in report.entries],
            classifications=classifications,
            nutrient_signals=signals,
        )

    def _resolve_entry(
        self, raw: RawBiomarkerEntryDTO, readings: list[BiomarkerReading]
    ) -> BloodReportEntry:
        name = raw.raw_biomarker_name.strip()

        if raw.value < 0:
            return BloodReportEntry(
                raw_biomarker_name=name,
                raw_value=raw.value,
                raw_unit=raw.unit,
                status="invalid_value",
                error_message="reported value must be non-negative",
            )

        biomarker = self._resolve_biomarker(name)
        if biomarker is None:
            return BloodReportEntry(
                raw_biomarker_name=name,
                raw_value=raw.value,
                raw_unit=raw.unit,
                status="unresolved_name",
                error_message=f"no known biomarker matches '{name}'",
            )

        if raw.unit is not None and raw.unit.strip().lower() != biomarker.unit.strip().lower():
            return BloodReportEntry(
                raw_biomarker_name=name,
                raw_value=raw.value,
                raw_unit=raw.unit,
                biomarker_id=biomarker.id,
                status="unit_mismatch",
                error_message=(
                    f"reported unit '{raw.unit}' does not match catalog unit "
                    f"'{biomarker.unit}' for {biomarker.name} — no automatic conversion is performed"
                ),
            )

        readings.append(BiomarkerReading(biomarker_id=biomarker.id, value=raw.value))
        return BloodReportEntry(
            raw_biomarker_name=name,
            raw_value=raw.value,
            raw_unit=raw.unit,
            biomarker_id=biomarker.id,
            status="resolved",
        )

    def _resolve_biomarker(self, name: str):
        exact = self._biomarker_repo.get_by_name(name)
        if exact is not None:
            return exact
        # Case-insensitive fallback only — no fuzzy/partial matching.
        lowered = name.lower()
        return next(
            (b for b in self._biomarker_repo.list_all() if b.name.lower() == lowered), None
        )
