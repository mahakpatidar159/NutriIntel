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
    BloodReportSummaryDTO,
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
            user_id=user_id, report_date=report_date, source_label=source_label, notes=notes,
            gender=gender, age_years=age_years,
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

    def list_reports(self, user_id: UUID, limit: int = 50, offset: int = 0) -> list[BloodReportSummaryDTO]:
        """The signed-in user's own report history, newest first."""
        reports = self._blood_report_repo.list_for_user(user_id, limit=limit, offset=offset)
        return [
            BloodReportSummaryDTO(
                blood_report_id=r.id,
                report_date=r.report_date,
                source_label=r.source_label,
                notes=r.notes,
                gender=r.gender,
                age_years=r.age_years,
                entry_count=len(r.entries),
                resolved_count=sum(1 for e in r.entries if e.status == "resolved"),
                created_at=r.created_at,
            )
            for r in reports
        ]

    def get_report(
        self,
        report_id: UUID,
        user_id: UUID,
        gender: str | None = None,
        age_years: int | None = None,
    ) -> BloodReportProcessingResultDTO | None:
        """Re-fetches one of THIS user's persisted reports and recomputes its
        classification/signals on demand (classification is never itself
        persisted, only the raw entries and their resolution status).

        Returns None when the report does not exist OR belongs to someone
        else — deliberately indistinguishable, so report IDs can't be probed.
        gender/age default to the values stored with the report; reports from
        before migration 0008 have none, so the caller must supply them
        (ValueError otherwise)."""
        report = self._blood_report_repo.get_by_id(report_id)
        if report is None or report.user_id != user_id:
            return None

        gender = gender or report.gender
        age_years = age_years if age_years is not None else report.age_years
        if gender is None or age_years is None:
            raise ValueError(
                "this report has no stored gender/age (it predates that feature); "
                "supply gender and age_years"
            )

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
