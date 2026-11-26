import uuid

from sqlalchemy import Enum, ForeignKey, Numeric, SmallInteger, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

GENDER_SCOPE = ("male", "female", "any")


class BloodBiomarker(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Catalog of measurable lab markers (Serum Ferritin, Vitamin B12,
    HbA1c, ...). This is the definition; demographic-specific normal
    ranges live in ReferenceRange so one biomarker can have several
    ranges (e.g. different thresholds for men vs. pregnant women).
    """
    __tablename__ = "blood_biomarkers"

    name: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    panel: Mapped[str | None] = mapped_column(String(100), nullable=True)  # e.g. "Iron Panel"
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Optional link to the nutrient this biomarker most directly reflects
    # (e.g. Serum Ferritin -> Iron), used to connect deficiency
    # detection to food recommendation.
    related_nutrient_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="SET NULL"), nullable=True
    )

    reference_ranges: Mapped[list["ReferenceRange"]] = relationship(back_populates="biomarker")


class ReferenceRange(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Demographic-scoped normal range for a biomarker, sourced from
    standard clinical/WHO guidelines. Biomarker classification
    (Normal / Borderline / Low / Severely Low) is computed by the
    service layer against these thresholds — never hardcoded.
    """
    __tablename__ = "reference_ranges"

    biomarker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("blood_biomarkers.id", ondelete="CASCADE"), nullable=False
    )
    gender: Mapped[str] = mapped_column(Enum(*GENDER_SCOPE, name="gender_scope"), nullable=False)
    age_min_years: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    age_max_years: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    low_threshold: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    high_threshold: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    severely_low_threshold: Mapped[float | None] = mapped_column(Numeric(12, 4), nullable=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False)  # e.g. "WHO", "ICMR-NIN"
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    biomarker: Mapped["BloodBiomarker"] = relationship(back_populates="reference_ranges")


class RecommendedDailyAllowance(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """RDA per nutrient, scoped by demographic + life stage (WHO/NIH/ICMR)."""
    __tablename__ = "recommended_daily_allowances"

    nutrient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False
    )
    gender: Mapped[str] = mapped_column(Enum(*GENDER_SCOPE, name="gender_scope"), nullable=False)
    age_min_years: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    age_max_years: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    life_stage: Mapped[str | None] = mapped_column(String(50), nullable=True)  # pregnancy, lactation
    # Some sources (e.g. ICMR-NIN) report distinct RDA values per
    # physical activity level (sedentary/moderate/heavy) because
    # activity-dependent nutrients (notably B-vitamins tied to energy
    # metabolism) genuinely differ by workload. Nullable because most
    # sources (WHO, NIH) don't stratify by activity level at all.
    activity_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    nutrient: Mapped["Nutrient"] = relationship(back_populates="rda_entries")


class UpperLimit(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Tolerable Upper Intake Level (UL) per nutrient — safety ceiling
    that the recommendation engine must never let a meal plan exceed."""
    __tablename__ = "upper_limits"

    nutrient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False
    )
    gender: Mapped[str] = mapped_column(Enum(*GENDER_SCOPE, name="gender_scope"), nullable=False)
    age_min_years: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    age_max_years: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # Mirrors RecommendedDailyAllowance.life_stage: some sources give
    # a distinct UL for pregnancy/lactation (e.g. ICMR-NIN's Vitamin A
    # UL is lower in pregnancy). Nullable — most rows have no life stage.
    life_stage: Mapped[str | None] = mapped_column(String(50), nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    nutrient: Mapped["Nutrient"] = relationship(back_populates="upper_limit_entries")
