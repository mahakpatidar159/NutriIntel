"""
Biomarker <-> Nutrient mapping.

Modeled as a full association *entity* (not a bare M2M table) because
the relationship itself carries meaning: a biomarker being LOW doesn't
always mean the mapped nutrient is deficient in the same direction,
and the strength of the inference varies (Ferritin -> Iron is a
strong, direct signal; Albumin -> Protein is weaker and confounded by
liver/kidney function). Those nuances live on this row, not on
either side of the relationship.
"""
import uuid

from sqlalchemy import Enum, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

# What an out-of-range biomarker reading implies about the mapped nutrient.
MAPPING_DIRECTION = ("low_indicates_deficiency", "high_indicates_excess", "bidirectional")


class BiomarkerNutrientMapping(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    One row = "this biomarker's abnormal reading is evidence about
    this nutrient's status". A biomarker can map to several nutrients
    (many-to-many) and a nutrient can be evidenced by several
    biomarkers (e.g. both Hemoglobin and Ferritin point to Iron) —
    both directions are ordinary FK lookups on this table.
    """
    __tablename__ = "biomarker_nutrient_mappings"
    __table_args__ = (
        UniqueConstraint("biomarker_id", "nutrient_id", name="uq_biomarker_nutrient"),
    )

    biomarker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("blood_biomarkers.id", ondelete="CASCADE"), nullable=False
    )
    nutrient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False
    )
    direction: Mapped[str] = mapped_column(Enum(*MAPPING_DIRECTION, name="mapping_direction"), nullable=False)
    # 0-1: how strong/direct the inference is. Ferritin->Iron ~0.9;
    # Albumin->Protein ~0.5 (confounded by inflammation, liver, kidney
    # function). Used by the Biomarker Interpreter to weight
    # conflicting signals and by the Confidence Score architecture.
    inference_strength: Mapped[float] = mapped_column(Numeric(3, 2), nullable=False)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    biomarker: Mapped["BloodBiomarker"] = relationship()  # noqa: F821
    nutrient: Mapped["Nutrient"] = relationship()  # noqa: F821
