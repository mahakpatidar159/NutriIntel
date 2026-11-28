"""DTOs for Phase 2: Blood Report Processing. Kept in their own module
(mirroring nutrition_intelligence/dto.py) since this is a distinct
sub-feature, not a Food/Nutrient response shape."""
from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.services.dto import BiomarkerClassificationDTO
from app.services.nutrition_intelligence.dto import NutrientSignal


class RawBiomarkerEntryDTO(BaseModel):
    """One line item exactly as submitted — before any name/unit
    resolution against the BloodBiomarker catalog."""
    raw_biomarker_name: str = Field(min_length=1, max_length=150)
    value: float
    unit: str | None = None


class BloodReportEntryResultDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    raw_biomarker_name: str
    raw_value: float
    raw_unit: str | None
    biomarker_id: UUID | None
    status: str  # resolved | unresolved_name | unit_mismatch | invalid_value
    error_message: str | None


class BloodReportSummaryDTO(BaseModel):
    """One row of the signed-in user's report history."""
    blood_report_id: UUID
    report_date: date
    source_label: str | None
    notes: str | None
    gender: str | None
    age_years: int | None
    entry_count: int
    resolved_count: int
    created_at: datetime | None = None  # when it was saved; tells same-day reports apart


class BloodReportProcessingResultDTO(BaseModel):
    blood_report_id: UUID
    report_date: date
    entries: list[BloodReportEntryResultDTO]
    classifications: list[BiomarkerClassificationDTO]
    nutrient_signals: list[NutrientSignal]
