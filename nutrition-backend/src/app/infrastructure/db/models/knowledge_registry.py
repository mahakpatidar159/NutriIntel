"""
Task 10: Knowledge Registry.

Every reference-data table in the platform (reference ranges, RDA/UL,
biomarker-nutrient mappings, symptoms, interactions, disease rules,
food aliases, ...) already carries a plain `source: str` column for a
quick human-readable label (e.g. "WHO", "NIH-ODS"). That's useful for
display but not enough to answer "exactly which version of which
published dataset produced this row, and when was it imported" — the
Knowledge Registry is the structured answer to that question.

Two tables:

  KnowledgeSource      — one row per distinct published dataset
                         version (e.g. "USDA FoodData Central,
                         April 2025 release"). Immutable once created;
                         a new dataset release is a new row, never an
                         UPDATE, so historical imports keep pointing
                         at the exact version that produced them.

  KnowledgeImportBatch  — one row per actual ETL run against a
                         KnowledgeSource. Records what happened
                         (row counts, validation failures, status) —
                         the audit trail for "when did this data last
                         change and did anything fail to import".

Reference-data tables that want structured provenance carry a
nullable `knowledge_source_id` FK (added via migration 0003) pointing
at the specific KnowledgeSource version that produced each row. It's
nullable because not every row need trace to a formally registered
dataset (e.g. a manually curated row), and because rows created before
Knowledge Registry adoption remain valid without backfill.
"""
import uuid
from datetime import date

from sqlalchemy import Date, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

# Single source of truth for dataset names. The Postgres enum, the ORM
# column, and the CSV row validator (row_schemas.KnowledgeSourceRow) all
# derive from this tuple. Every `dataset_name` an importer passes to
# `_start_batch` MUST appear here — and any addition needs an Alembic
# migration doing `ALTER TYPE dataset_name ADD VALUE` (see 0007).
DATASET_NAME = (
    "biomarker_reference_ranges",
    "biomarker_nutrient_mapping",
    "serving_sizes",
    "food_interactions",
    "drug_food_interactions",
    "deficiency_symptoms",
    "toxicity_symptoms",
    "disease_nutrition_rules",
    "food_aliases",
    "usda_fdc",
    "ifct",
    "who_guidelines",
    "nih_ods",
    "other",
    # Added in migration 0007 — importers used these names but the enum
    # never had them, so every ICMR RDA/UL import crashed.
    "recommended_daily_allowances",
    "upper_limits",
    "biomarker_catalog",
)
IMPORT_BATCH_STATUS = ("pending", "success", "partial_failure", "failed")


class KnowledgeSource(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "knowledge_sources"

    dataset_name: Mapped[str] = mapped_column(Enum(*DATASET_NAME, name="dataset_name"), nullable=False)
    publisher: Mapped[str] = mapped_column(String(200), nullable=False)  # e.g. "WHO", "NIH ODS", "ICMR-NIN"
    version_label: Mapped[str] = mapped_column(String(100), nullable=False)  # e.g. "2023 release", "v2.1"
    source_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    license: Mapped[str | None] = mapped_column(String(200), nullable=True)
    retrieved_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    checksum: Mapped[str | None] = mapped_column(String(128), nullable=True)  # sha256 of the raw file
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    import_batches: Mapped[list["KnowledgeImportBatch"]] = relationship(back_populates="knowledge_source")


class KnowledgeImportBatch(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "knowledge_import_batches"

    # Nullable (migration 0007): an import may legitimately run before its
    # dataset/version was registered in the Knowledge Registry — importers
    # warn and proceed without structured provenance. This column used to
    # be NOT NULL, which made every such import crash with an
    # IntegrityError. `dataset_name` below keeps such a batch auditable.
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="CASCADE"), nullable=True
    )
    dataset_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(Enum(*IMPORT_BATCH_STATUS, name="import_batch_status"), nullable=False)
    rows_read: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rows_loaded: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rows_failed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    imported_by: Mapped[str | None] = mapped_column(String(100), nullable=True)  # operator/service identity

    knowledge_source: Mapped["KnowledgeSource | None"] = relationship(back_populates="import_batches")
