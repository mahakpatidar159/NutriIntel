"""
DTOs for Phase 6: Progress Tracking.

`ProgressRecordDTO` mirrors the raw `ProgressRecord` row. The trend
DTOs are the service layer's own output — `status` per point is
computed by reusing `BiomarkerService._determine_status` (via
`BiomarkerService.classify_value`), never re-implemented here, and
`trend_direction` is a plain arithmetic comparison over threshold
distances already stored in the reference-range data — no new
clinical fact is introduced, see `service.py`.
"""
from datetime import date
from uuid import UUID

from pydantic import BaseModel, ConfigDict

TREND_DIRECTIONS = ("improving", "worsening", "stable", "insufficient_data")


class ProgressRecordDTO(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    biomarker_id: UUID
    value: float
    recorded_at: date


class ProgressTrendPointDTO(BaseModel):
    recorded_at: date
    value: float
    status: str  # normal | borderline | low | severely_low | high


class BiomarkerTrendDTO(BaseModel):
    biomarker_id: UUID
    biomarker_name: str
    unit: str
    points: list[ProgressTrendPointDTO]
    trend_direction: str  # one of TREND_DIRECTIONS
