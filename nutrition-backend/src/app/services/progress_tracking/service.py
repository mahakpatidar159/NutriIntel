"""
Phase 6 — Progress Tracking service.

Scope, per HANDOFF.md item 6: chart a user's biomarker values over
time. This is deliberately the simplest possible feature that
delivers that: a `ProgressRecord` is one (user, biomarker, value,
date) point, recorded directly via the API — there is no automatic
derivation from Blood Report Processing (Phase 2) in this phase.
`progress_records` already existed as a placeholder table with an
FK to `users` (not session-inferred, since Auth is Phase 7 — every
method here takes an explicit `user_id`), so no migration was
needed.

Two responsibilities:

  1. `record_value` — persist one data point. Reuses the same
     "resolve the biomarker, reject negative values" validation shape
     as `BloodReportProcessingService._resolve_entry`, but as a
     single call rather than a batch, since this endpoint isn't a
     report submission.
  2. `get_trends` — re-fetch history and classify every point via the
     *existing* `BiomarkerService` (never re-implemented here), then
     group by biomarker and compute a `trend_direction`. The
     direction is derived from `deviation`: how far a value sits
     outside its own reference range, expressed as a fraction of the
     range's width (0 inside the normal band, growing the further
     outside it a value is). This is arithmetic over thresholds that
     are already looked up from the database per classification —
     it does not introduce, hardcode, or guess any new scientific
     value; it's the same category of derived/UX constant as
     `BiomarkerService`'s borderline-margin calculation.
"""
from collections import defaultdict
from datetime import date
from uuid import UUID

from app.domain.repositories.progress_record_repository import ProgressRecordRepository
from app.domain.repositories.reference_data_repository import BiomarkerRepository
from app.infrastructure.db.models.future import ProgressRecord
from app.services.biomarker_service import (
    BiomarkerNotFoundError,
    BiomarkerService,
    ReferenceRangeNotFoundError,
)
from app.services.dto import BiomarkerClassificationDTO
from app.services.progress_tracking.dto import (
    BiomarkerTrendDTO,
    ProgressRecordDTO,
    ProgressTrendPointDTO,
)


class InvalidProgressValueError(Exception):
    pass


class ProgressTrackingService:
    def __init__(
        self,
        progress_repo: ProgressRecordRepository,
        biomarker_repo: BiomarkerRepository,
        biomarker_service: BiomarkerService,
    ) -> None:
        self._progress_repo = progress_repo
        self._biomarker_repo = biomarker_repo
        self._biomarker_service = biomarker_service

    def record_value(
        self, user_id: UUID, biomarker_id: UUID, value: float, recorded_at: date
    ) -> ProgressRecordDTO:
        if value < 0:
            raise InvalidProgressValueError("reported value must be non-negative")

        biomarker = self._biomarker_repo.get_by_id(biomarker_id)
        if biomarker is None:
            raise BiomarkerNotFoundError(f"Biomarker {biomarker_id} not found")

        record = ProgressRecord(
            user_id=user_id, biomarker_id=biomarker_id, value=value, recorded_at=recorded_at
        )
        saved = self._progress_repo.add(record)
        return ProgressRecordDTO.model_validate(saved)

    def get_trends(
        self,
        user_id: UUID,
        gender: str,
        age_years: int,
        biomarker_id: UUID | None = None,
    ) -> list[BiomarkerTrendDTO]:
        records = self._progress_repo.list_for_user(user_id, biomarker_id=biomarker_id)
        if not records:
            return []

        by_biomarker: dict[UUID, list[ProgressRecord]] = defaultdict(list)
        for record in records:
            by_biomarker[record.biomarker_id].append(record)

        trends: list[BiomarkerTrendDTO] = []
        for bio_id, bio_records in by_biomarker.items():
            # repository already returns chronological order per
            # user; grouping preserves that relative order within
            # each biomarker's sublist.
            points: list[ProgressTrendPointDTO] = []
            deviations: list[float] = []
            biomarker_name: str | None = None
            unit: str | None = None

            for record in bio_records:
                try:
                    classification = self._biomarker_service.classify_value(
                        bio_id, float(record.value), gender, age_years
                    )
                except (BiomarkerNotFoundError, ReferenceRangeNotFoundError):
                    # No reference range for this demographic — skip
                    # the point rather than guessing a status for it,
                    # consistent with this project's "never guess"
                    # stance (mirrors Phase 4's missing-RDA skip).
                    continue

                biomarker_name = classification.biomarker_name
                unit = classification.unit
                deviations.append(self._deviation(classification))
                points.append(
                    ProgressTrendPointDTO(
                        recorded_at=record.recorded_at,
                        value=float(record.value),
                        status=classification.status,
                    )
                )

            if not points or biomarker_name is None or unit is None:
                continue

            trends.append(
                BiomarkerTrendDTO(
                    biomarker_id=bio_id,
                    biomarker_name=biomarker_name,
                    unit=unit,
                    points=points,
                    trend_direction=self._trend_direction(deviations),
                )
            )

        return trends

    @staticmethod
    def _deviation(classification: BiomarkerClassificationDTO) -> float:
        """0.0 if the value is within [low_threshold, high_threshold];
        otherwise the distance outside that band, as a fraction of
        the band's width. Guards a zero-width range (shouldn't occur
        given upstream validation, but this is read-only math, not a
        write path, so fail safe rather than raise)."""
        span = classification.high_threshold - classification.low_threshold
        if span <= 0:
            return 0.0
        if classification.reported_value < classification.low_threshold:
            return (classification.low_threshold - classification.reported_value) / span
        if classification.reported_value > classification.high_threshold:
            return (classification.reported_value - classification.high_threshold) / span
        return 0.0

    @staticmethod
    def _trend_direction(deviations: list[float]) -> str:
        if len(deviations) < 2:
            return "insufficient_data"
        first, last = deviations[0], deviations[-1]
        if last < first:
            return "improving"
        if last > first:
            return "worsening"
        return "stable"
