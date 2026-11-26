"""Reusable column mixins shared across ORM models."""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column


class UUIDPrimaryKeyMixin:
    """UUID primary keys avoid leaking sequential row counts and merge
    cleanly across independently-ingested datasets (USDA, IFCT, ...)."""

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )


class TimestampMixin:
    """created_at / updated_at audit columns."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class SourceProvenanceMixin:
    """
    Tracks which external dataset a row originated from and that
    dataset's own identifier for the record. This is what makes the
    ingestion pipeline extensible: every importer just needs to fill
    in `source` and `source_ref_id`, and duplicate-detection /
    re-import logic can rely on the (source, source_ref_id) pair
    instead of guessing.
    """
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    source_ref_id: Mapped[str] = mapped_column(String(100), nullable=False)
