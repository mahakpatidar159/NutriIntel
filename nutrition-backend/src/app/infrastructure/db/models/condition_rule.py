"""
Task 8 (this phase): Disease-specific Nutrition Rules dataset.

Two rule tables sharing one condition catalog, because clinical
nutrition guidance for a condition comes in both flavors depending on
the source: nutrient-level thresholds (CKD -> limit potassium to
Xmg/day) and whole-food guidance that isn't reducible to one nutrient
(liver disease -> avoid raw shellfish; neutropenia -> avoid
unpasteurized foods). Modeling both against a common
`MedicalCondition` catalog keeps a single place to look up "what does
this condition imply" while letting the recommendation layer (built
in a prior phase, not modified here) apply nutrient-level rules via
`ConditionNutrientRule` the same way it already applies RDA/UL, and
whole-food exclusions via `ConditionFoodRule` alongside the existing
DietaryTag / MedicalContraindicationFilter mechanism.
"""
import uuid

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

NUTRIENT_RULE_TYPE = ("limit", "increase", "avoid", "monitor")
FOOD_RULE_TYPE = ("avoid", "limit", "encourage")
RULE_SEVERITY = ("critical", "advisory")


class MedicalCondition(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "medical_conditions"

    name: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)  # e.g. "Chronic Kidney Disease"
    icd10_code: Mapped[str | None] = mapped_column(String(10), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    nutrient_rules: Mapped[list["ConditionNutrientRule"]] = relationship(back_populates="condition")
    food_rules: Mapped[list["ConditionFoodRule"]] = relationship(back_populates="condition")


class ConditionNutrientRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "condition_nutrient_rules"

    condition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("medical_conditions.id", ondelete="CASCADE"), nullable=False
    )
    nutrient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False
    )
    rule_type: Mapped[str] = mapped_column(Enum(*NUTRIENT_RULE_TYPE, name="nutrient_rule_type"), nullable=False)
    max_amount: Mapped[float | None] = mapped_column(Numeric(12, 4), nullable=True)
    min_amount: Mapped[float | None] = mapped_column(Numeric(12, 4), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(20), nullable=True)
    severity: Mapped[str] = mapped_column(Enum(*RULE_SEVERITY, name="rule_severity"), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    condition: Mapped["MedicalCondition"] = relationship(back_populates="nutrient_rules")
    nutrient: Mapped["Nutrient"] = relationship()  # noqa: F821


class ConditionFoodRule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "condition_food_rules"
    __table_args__ = (
        CheckConstraint(
            "(food_id IS NOT NULL) != (food_category_id IS NOT NULL)",
            name="ck_condition_food_rule_exactly_one_target",
        ),
    )

    condition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("medical_conditions.id", ondelete="CASCADE"), nullable=False
    )
    food_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="CASCADE"), nullable=True
    )
    food_category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("food_categories.id", ondelete="CASCADE"), nullable=True
    )
    rule_type: Mapped[str] = mapped_column(Enum(*FOOD_RULE_TYPE, name="food_rule_type"), nullable=False)
    severity: Mapped[str] = mapped_column(Enum(*RULE_SEVERITY, name="rule_severity"), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    condition: Mapped["MedicalCondition"] = relationship(back_populates="food_rules")
    food: Mapped["Food | None"] = relationship()  # noqa: F821
    food_category: Mapped["FoodCategory | None"] = relationship()  # noqa: F821
