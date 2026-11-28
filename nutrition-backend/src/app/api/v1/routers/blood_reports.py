from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import get_blood_report_service, get_current_user
from app.services.auth.dto import UserDTO
from app.services.blood_report_dto import (
    BloodReportProcessingResultDTO,
    BloodReportSummaryDTO,
    RawBiomarkerEntryDTO,
)
from app.services.blood_report_service import BloodReportProcessingService

# Every route requires a valid login token and only ever touches the
# signed-in user's own reports. (Before this, none of these routes checked
# a token at all, and trusted a client-supplied user_id.)
router = APIRouter(prefix="/blood-reports", tags=["Blood Report Processing"])


class SubmitBloodReportRequest(BaseModel):
    # NOTE: no user_id — the owner is always the authenticated user. A
    # leftover `user_id` sent by an old client is ignored, never trusted.
    gender: str = Field(pattern="^(male|female)$")
    age_years: int = Field(ge=0, le=130)
    report_date: date
    source_label: str | None = Field(default=None, max_length=100)
    notes: str | None = None
    entries: list[RawBiomarkerEntryDTO] = Field(min_length=1)


@router.post("", response_model=BloodReportProcessingResultDTO)
def submit_blood_report(
    body: SubmitBloodReportRequest,
    current_user: UserDTO = Depends(get_current_user),
    service: BloodReportProcessingService = Depends(get_blood_report_service),
):
    """
    Accepts a structured blood report (named biomarker readings — not
    a raw file; document/OCR parsing is out of scope here), resolves
    each entry against the biomarker catalog, persists the report
    (including entries that failed to resolve) under the signed-in user,
    and returns the Nutrition Intelligence Layer's interpretation of
    whatever resolved cleanly.
    """
    return service.process_report(
        user_id=current_user.id,
        gender=body.gender,
        age_years=body.age_years,
        report_date=body.report_date,
        entries=body.entries,
        source_label=body.source_label,
        notes=body.notes,
    )


@router.get("", response_model=list[BloodReportSummaryDTO])
def list_my_blood_reports(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user: UserDTO = Depends(get_current_user),
    service: BloodReportProcessingService = Depends(get_blood_report_service),
):
    """The signed-in user's report history, newest first."""
    return service.list_reports(current_user.id, limit=limit, offset=offset)


@router.get("/{report_id}", response_model=BloodReportProcessingResultDTO)
def get_blood_report(
    report_id: UUID,
    gender: str | None = Query(default=None, pattern="^(male|female)$"),
    age_years: int | None = Query(default=None, ge=0, le=130),
    current_user: UserDTO = Depends(get_current_user),
    service: BloodReportProcessingService = Depends(get_blood_report_service),
):
    """
    One of the signed-in user's own reports. gender/age_years are optional:
    they default to the values stored with the report; only reports created
    before they were stored require them as query params. A report that
    doesn't exist and one that belongs to someone else both return 404.
    """
    try:
        result = service.get_report(report_id, current_user.id, gender, age_years)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail=f"Blood report {report_id} not found")
    return result
