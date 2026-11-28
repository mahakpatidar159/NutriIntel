"""
Phase 2 — Blood Report Processing.

A BloodReport is one lab report a user submits (structured — a list
of named biomarker readings, not a raw PDF/image; OCR/document
parsing is out of scope for this backend phase). Each line item is
kept as its own BloodReportEntry row, including ones that failed to
resolve, so a user or reviewer can see *why* a value wasn't
interpreted rather than having it silently vanish.

Deliberately NOT linked to `progress_records` yet: Progress Tracking
(Phase 6) hasn't been built, and its repository doesn't exist yet.
Wiring that link is Phase 6's job, added as an additive migration
then — matching how this project has already extended RDA/UL with
knowledge_source_id after the fact rather than guessing ahead.
"""
import uuid
from datetime import date

from sqlalchemy import Date, Enum, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

# unresolved_name: no BloodBiomarker matches the submitted name (even
#   case-insensitively) — never guessed via fuzzy matching, mirrors
#   the food-alias importer's stance on not guessing name matches.
# unit_mismatch: the name resolved, but the reported unit doesn't
#   match the catalog's unit for that biomarker — no unit conversion
#   is performed automatically, since a wrong guessed conversion
#   factor would be worse than surfacing the mismatch.
# invalid_value: the reported value itself isn't usable (e.g. negative
#   for a concentration that can't be negative).
ENTRY_STATUS = ("resolved", "unresolved_name", "unit_mismatch", "invalid_value")


class BloodReport(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One submitted lab report for one user."""
    __tablename__ = "blood_reports"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    report_date: Mapped[date] = mapped_column(Date, nullable=False)
    # Demographics the report was submitted with. Classification depends on them, so
    # storing them lets a saved report be reopened without asking again. NULL for
    # reports created before migration 0008 (callers must then supply them).
    gender: Mapped[str | None] = mapped_column(String(10), nullable=True)
    age_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_label: Mapped[str | None] = mapped_column(String(100), nullable=True)  # e.g. lab/provider name
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    entries: Mapped[list["BloodReportEntry"]] = relationship(
        back_populates="blood_report", cascade="all, delete-orphan"
    )


class BloodReportEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One reported biomarker line item, as originally submitted, plus
    its resolution outcome against the BloodBiomarker catalog."""
    __tablename__ = "blood_report_entries"

    blood_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("blood_reports.id", ondelete="CASCADE"), nullable=False
    )
    raw_biomarker_name: Mapped[str] = mapped_column(String(150), nullable=False)
    raw_value: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    raw_unit: Mapped[str | None] = mapped_column(String(20), nullable=True)

    biomarker_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("blood_biomarkers.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(Enum(*ENTRY_STATUS, name="blood_report_entry_status"), nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)

    blood_report: Mapped["BloodReport"] = relationship(back_populates="entries")
