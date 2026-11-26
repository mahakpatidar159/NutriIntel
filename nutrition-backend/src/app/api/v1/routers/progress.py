"""
Progress Tracking endpoints (Phase 6).

This file previously held one `501 Not Implemented` stub endpoint —
explicitly placeholder scaffolding from an earlier phase, meant to be
filled in here (same situation `meal_plans.py` was in for Phase 5;
replacing it is completing planned placeholder work, not modifying
existing logic).
"""
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import get_progress_tracking_service
from app.services.progress_tracking.dto import BiomarkerTrendDTO, ProgressRecordDTO
from app.services.progress_tracking.service import (
    InvalidProgressValueError,
    ProgressTrackingService,
)
from app.services.biomarker_service import BiomarkerNotFoundError

router = APIRouter(prefix="/progress", tags=["Progress Tracking"])


class RecordProgressValueRequest(BaseModel):
    user_id: UUID
    biomarker_id: UUID
    value: float = Field(description="Reported value, in the biomarker catalog's unit.")
    recorded_at: date


@router.post("", response_model=ProgressRecordDTO)
def record_progress_value(
    body: RecordProgressValueRequest,
    service: ProgressTrackingService = Depends(get_progress_tracking_service),
):
    """
    Records one tracked data point (e.g. one biomarker value taken
    from a blood report, or entered directly). Does not itself
    interpret the value — classification is demographic-dependent and
    is only ever computed on read, by `GET /progress/{user_id}/trends`,
    consistent with how classification is handled everywhere else in
    this codebase (never persisted as a fixed status).
    (`value` isn't schema-constrained to `ge=0` here — the negative
    check happens in the service layer, via `InvalidProgressValueError`
    below, so it's exercised the same way for direct service callers
    as for this endpoint.)
    """
    try:
        return service.record_value(
            user_id=body.user_id,
            biomarker_id=body.biomarker_id,
            value=body.value,
            recorded_at=body.recorded_at,
        )
    except BiomarkerNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidProgressValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/{user_id}/trends", response_model=list[BiomarkerTrendDTO])
def get_progress_trends(
    user_id: UUID,
    gender: str = Query(pattern="^(male|female)$"),
    age_years: int = Query(ge=0, le=130),
    biomarker_id: UUID | None = Query(default=None, description="Narrow to a single biomarker."),
    service: ProgressTrackingService = Depends(get_progress_tracking_service),
):
    """
    gender/age_years are required query params for the same reason as
    `GET /blood-reports/{id}` — classification is demographic-dependent
    and is computed fresh here, never persisted. Returns one entry per
    biomarker the user has recorded values for (or a single entry if
    `biomarker_id` is given), each with its full point history and a
    computed `trend_direction` — see service.py for how that's derived.
    """
    return service.get_trends(user_id, gender=gender, age_years=age_years, biomarker_id=biomarker_id)
