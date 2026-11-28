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

from app.api.deps import get_current_user, get_progress_tracking_service
from app.services.auth.dto import UserDTO
from app.services.progress_tracking.dto import BiomarkerTrendDTO, ProgressRecordDTO
from app.services.progress_tracking.service import (
    InvalidProgressValueError,
    ProgressTrackingService,
)
from app.services.biomarker_service import BiomarkerNotFoundError

router = APIRouter(prefix="/progress", tags=["Progress Tracking"])


class RecordProgressValueRequest(BaseModel):
    # No user_id: the owner is always the authenticated user.
    biomarker_id: UUID
    value: float = Field(description="Reported value, in the biomarker catalog's unit.")
    recorded_at: date


@router.post("", response_model=ProgressRecordDTO)
def record_progress_value(
    body: RecordProgressValueRequest,
    current_user: UserDTO = Depends(get_current_user),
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
            user_id=current_user.id,
            biomarker_id=body.biomarker_id,
            value=body.value,
            recorded_at=body.recorded_at,
        )
    except BiomarkerNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except InvalidProgressValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/trends", response_model=list[BiomarkerTrendDTO])
def get_my_progress_trends(
    gender: str = Query(pattern="^(male|female)$"),
    age_years: int = Query(ge=0, le=130),
    biomarker_id: UUID | None = Query(default=None, description="Narrow to a single biomarker."),
    current_user: UserDTO = Depends(get_current_user),
    service: ProgressTrackingService = Depends(get_progress_tracking_service),
):
    """
    The signed-in user's own trends. gender/age_years are required query
    params for the same reason as elsewhere — classification is
    demographic-dependent and is computed fresh here, never persisted.
    Returns one entry per biomarker the user has recorded values for (or a
    single entry if `biomarker_id` is given), each with its full point
    history and a computed `trend_direction` — see service.py.
    """
    return service.get_trends(current_user.id, gender=gender, age_years=age_years, biomarker_id=biomarker_id)


@router.get("/{user_id}/trends", response_model=list[BiomarkerTrendDTO])
def get_progress_trends(
    user_id: UUID,
    gender: str = Query(pattern="^(male|female)$"),
    age_years: int = Query(ge=0, le=130),
    biomarker_id: UUID | None = Query(default=None, description="Narrow to a single biomarker."),
    current_user: UserDTO = Depends(get_current_user),
    service: ProgressTrackingService = Depends(get_progress_tracking_service),
):
    """Kept for existing clients; prefer `GET /progress/trends`. Only your own
    user_id is accepted — anyone else's is a 404, exactly like an unknown user."""
    if user_id != current_user.id:
        raise HTTPException(status_code=404, detail="not found")
    return service.get_trends(user_id, gender=gender, age_years=age_years, biomarker_id=biomarker_id)
