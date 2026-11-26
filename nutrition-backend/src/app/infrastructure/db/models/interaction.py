"""
Interaction modeling.

Two kinds of interaction matter for recommendations:
  1. Nutrient <-> Nutrient  (Iron + Vitamin C -> better absorption)
  2. Nutrient <-> Substance (Iron + Tea tannins -> worse absorption;
     Vitamin K + Warfarin -> drug interaction)

Rather than a separate table per interacting-thing type, `Substance`
is a catalog of anything-that-isn't-a-nutrient-but-interacts-with-one
(beverage compounds, supplements, drugs), and `NutrientInteraction`
points at *either* a second nutrient *or* a substance via two
nullable FKs with a DB-level CHECK ensuring exactly one is set. This
keeps one query shape (`get_interactions_for_nutrient`) working for
both food-food and drug-food interactions instead of maintaining two
parallel interaction tables.
"""
import uuid

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

SUBSTANCE_CATEGORY = ("food_compound", "beverage_compound", "supplement", "drug")
INTERACTION_TYPE = ("synergistic", "antagonistic", "neutral_caution")


class Substance(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Non-nutrient interacting agent: tannins (tea), caffeine,
    calcium supplements, named drugs (e.g. Levothyroxine, Warfarin)."""
    __tablename__ = "substances"

    name: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    category: Mapped[str] = mapped_column(Enum(*SUBSTANCE_CATEGORY, name="substance_category"), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class NutrientInteraction(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "nutrient_interactions"
    __table_args__ = (
        CheckConstraint(
            "(related_nutrient_id IS NOT NULL) != (related_substance_id IS NOT NULL)",
            name="ck_interaction_exactly_one_target",
        ),
    )

    nutrient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False
    )
    related_nutrient_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=True
    )
    related_substance_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("substances.id", ondelete="CASCADE"), nullable=True
    )
    interaction_type: Mapped[str] = mapped_column(Enum(*INTERACTION_TYPE, name="interaction_type"), nullable=False)
    # Signed % change to absorption/utilization of `nutrient_id` when
    # co-consumed with the related nutrient/substance. Positive =
    # improves absorption (Vitamin C + Iron), negative = reduces it
    # (Tea tannins + Iron). NULL when the effect is qualitative only
    # (e.g. a drug interaction flagged for caution, not quantified).
    absorption_modifier_percent: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    effect_description: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(255), nullable=False)
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    nutrient: Mapped["Nutrient"] = relationship(foreign_keys=[nutrient_id])  # noqa: F821
    related_nutrient: Mapped["Nutrient | None"] = relationship(foreign_keys=[related_nutrient_id])  # noqa: F821
    related_substance: Mapped["Substance | None"] = relationship(foreign_keys=[related_substance_id])
