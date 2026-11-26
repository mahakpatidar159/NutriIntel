"""
Nutrient Knowledge Base — everything about a nutrient beyond "how
much is in this food": deficiency/excess symptoms, how well the body
actually absorbs it (bioavailability, which varies by chemical form
and by food matrix), and the scientific literature backing each
claim. RDA/UL already live in biomarker.py (RecommendedDailyAllowance,
UpperLimit); food-source amounts already live in food_nutrients —
this module deliberately does not duplicate either.
"""
import uuid

from sqlalchemy import Enum, ForeignKey, Numeric, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

SYMPTOM_SEVERITY = ("mild", "moderate", "severe")
REFERENCE_SOURCE_TYPE = ("peer_reviewed_journal", "government_guideline", "clinical_review", "other")


class DeficiencySymptom(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "nutrient_deficiency_symptoms"

    nutrient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False
    )
    symptom: Mapped[str] = mapped_column(String(500), nullable=False)
    severity: Mapped[str] = mapped_column(Enum(*SYMPTOM_SEVERITY, name="symptom_severity"), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    nutrient: Mapped["Nutrient"] = relationship()  # noqa: F821


class ExcessSymptom(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """AKA 'Toxicity Symptoms' in dataset documentation — same
    concept (nutrient consumed in excess), table/class names kept
    stable for backward compatibility with the Nutrition Intelligence
    Layer phase that introduced them."""
    __tablename__ = "nutrient_excess_symptoms"

    nutrient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False
    )
    symptom: Mapped[str] = mapped_column(String(500), nullable=False)
    severity: Mapped[str] = mapped_column(Enum(*SYMPTOM_SEVERITY, name="symptom_severity"), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    nutrient: Mapped["Nutrient"] = relationship()  # noqa: F821


class BioavailabilityProfile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    How much of a nutrient the body actually absorbs — this varies by
    chemical form (heme vs. non-heme iron) and optionally by the food
    category delivering it, which is why `food_category_id` is
    nullable: a row can state a general figure for the nutrient's
    form, or a more specific figure scoped to a food category.
    """
    __tablename__ = "nutrient_bioavailability_profiles"

    nutrient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False
    )
    food_category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("food_categories.id", ondelete="SET NULL"), nullable=True
    )
    chemical_form: Mapped[str | None] = mapped_column(String(100), nullable=True)  # e.g. "heme", "non-heme"
    bioavailability_percent: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False)
    absorption_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False)

    nutrient: Mapped["Nutrient"] = relationship()  # noqa: F821


class ScientificReference(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A single citable source. Linked to nutrients (and reused by
    interactions) via explicit join tables rather than a generic
    polymorphic FK, so referential integrity stays enforced by
    Postgres rather than by application code."""
    __tablename__ = "scientific_references"

    citation: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    publisher: Mapped[str | None] = mapped_column(String(200), nullable=True)
    publication_year: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    source_type: Mapped[str] = mapped_column(
        Enum(*REFERENCE_SOURCE_TYPE, name="reference_source_type"), nullable=False
    )


class NutrientReference(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Join table: which references back a given nutrient's profile
    (RDA, UL, symptoms, bioavailability claims, etc.)."""
    __tablename__ = "nutrient_references"

    nutrient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False
    )
    reference_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("scientific_references.id", ondelete="CASCADE"), nullable=False
    )
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)  # what this reference supports

    nutrient: Mapped["Nutrient"] = relationship()  # noqa: F821
    reference: Mapped["ScientificReference"] = relationship()
