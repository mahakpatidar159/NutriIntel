"""
Task 4 (this phase): Food Interactions dataset.

Distinct from `nutrient_interactions` (built in the Nutrition
Intelligence Layer phase, which models absorption effects at the
*nutrient* level — e.g. Iron + Vitamin C). Published "food interaction"
datasets frequently report effects in terms of whole foods or food
compounds rather than isolated nutrients (e.g. "Spinach (oxalates) +
dairy reduces calcium absorption" as a food-level claim, independent
of stating a specific nutrient pairing). This table is the ETL target
for that shape of data; `nutrient_interactions` remains the target
for nutrient-level claims. The ranking engine's InteractionService can
draw on either.
"""
import uuid

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

FOOD_INTERACTION_TYPE = ("synergistic", "antagonistic", "neutral_caution")


class FoodInteraction(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "food_interactions"
    __table_args__ = (
        CheckConstraint(
            "(interacting_food_id IS NOT NULL) != (interacting_substance_id IS NOT NULL)",
            name="ck_food_interaction_exactly_one_target",
        ),
        CheckConstraint("food_id != interacting_food_id", name="ck_food_interaction_not_self"),
    )

    food_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="CASCADE"), nullable=False
    )
    interacting_food_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="CASCADE"), nullable=True
    )
    interacting_substance_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("substances.id", ondelete="CASCADE"), nullable=True
    )
    interaction_type: Mapped[str] = mapped_column(
        Enum(*FOOD_INTERACTION_TYPE, name="food_interaction_type"), nullable=False
    )
    mechanism: Mapped[str | None] = mapped_column(Text, nullable=True)  # e.g. "oxalate binding"
    effect_description: Mapped[str] = mapped_column(Text, nullable=False)
    net_effect_percent: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    food: Mapped["Food"] = relationship(foreign_keys=[food_id])  # noqa: F821
    interacting_food: Mapped["Food | None"] = relationship(foreign_keys=[interacting_food_id])  # noqa: F821
    interacting_substance: Mapped["Substance | None"] = relationship()  # noqa: F821
