from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import get_blood_report_service
from app.services.blood_report_dto import BloodReportProcessingResultDTO, RawBiomarkerEntryDTO
from app.services.blood_report_service import BloodReportProcessingService

router = APIRouter(prefix="/blood-reports", tags=["Blood Report Processing"])


class SubmitBloodReportRequest(BaseModel):
    user_id: UUID
    gender: str = Field(pattern="^(male|female)$")
    age_years: int = Field(ge=0, le=130)
    report_date: date
    source_label: str | None = Field(default=None, max_length=100)
    notes: str | None = None
    entries: list[RawBiomarkerEntryDTO] = Field(min_length=1)


@router.post("", response_model=BloodReportProcessingResultDTO)
def submit_blood_report(
    body: SubmitBloodReportRequest,
    service: BloodReportProcessingService = Depends(get_blood_report_service),
):
    """
    Accepts a structured blood report (named biomarker readings — not
    a raw file; document/OCR parsing is out of scope here), resolves
    each entry against the biomarker catalog, persists the report
    (including entries that failed to resolve), and returns the
    existing Nutrition Intelligence Layer's interpretation of whatever
    resolved cleanly.
    """
    return service.process_report(
        user_id=body.user_id,
        gender=body.gender,
        age_years=body.age_years,
        report_date=body.report_date,
        entries=body.entries,
        source_label=body.source_label,
        notes=body.notes,
    )


@router.get("/{report_id}", response_model=BloodReportProcessingResultDTO)
def get_blood_report(
    report_id: UUID,
    gender: str = Query(pattern="^(male|female)$"),
    age_years: int = Query(ge=0, le=130),
    service: BloodReportProcessingService = Depends(get_blood_report_service),
):
    """
    gender/age_years are required query params because classification
    is demographic-dependent and is never persisted (mirrors
    POST /biomarkers/{id}/classify elsewhere in this API) — only the
    raw entries and their resolution status are stored.
    """
    result = service.get_report(report_id, gender, age_years)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Blood report {report_id} not found")
    return result
