"""
Task 5 (this phase): Drug-Food Interactions dataset.

Deliberately its own table rather than reusing `nutrient_interactions`:
real clinical drug-food interaction data (e.g. FDA/NIH drug-nutrient
interaction lists) usually isn't nutrient-anchored at all — "grapefruit
juice inhibits CYP3A4 metabolism of many statins" and "tyramine-rich
aged/fermented foods + MAOIs -> hypertensive crisis" are food/compound
effects on a drug's action, not absorption modifiers of a specific
nutrient — and they carry clinical severity grading that plain
synergistic/antagonistic doesn't capture.

The "food side" of a row is polymorphic across three nullable FKs
(nutrient / food / food_category), matching how source data is
reported at different granularities; a CHECK constraint enforces
exactly one is set.
"""
import uuid

from sqlalchemy import CheckConstraint, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

CLINICAL_SEVERITY = ("contraindicated", "serious", "moderate", "minor")


class DrugFoodInteraction(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "drug_food_interactions"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(nutrient_id, food_id, food_category_id) = 1",
            name="ck_drug_food_interaction_exactly_one_target",
        ),
    )

    drug_substance_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("substances.id", ondelete="CASCADE"), nullable=False
    )
    nutrient_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=True
    )
    food_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="CASCADE"), nullable=True
    )
    food_category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("food_categories.id", ondelete="CASCADE"), nullable=True
    )
    severity: Mapped[str] = mapped_column(Enum(*CLINICAL_SEVERITY, name="clinical_severity"), nullable=False)
    mechanism: Mapped[str | None] = mapped_column(Text, nullable=True)
    effect_description: Mapped[str] = mapped_column(Text, nullable=False)
    clinical_recommendation: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String(255), nullable=False)
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    drug_substance: Mapped["Substance"] = relationship()  # noqa: F821
    nutrient: Mapped["Nutrient | None"] = relationship()  # noqa: F821
    food: Mapped["Food | None"] = relationship()  # noqa: F821
    food_category: Mapped["FoodCategory | None"] = relationship()  # noqa: F821
