import uuid

from sqlalchemy import Boolean, Enum, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

NUTRIENT_TYPES = ("macronutrient", "vitamin", "mineral", "trace_element", "other")


class Nutrient(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Master nutrient dictionary (Iron, Vitamin D, Protein, ...).
    Every dataset's nutrient naming is normalized to rows in this
    table during ingestion so "Fe" (USDA) and "Iron" (IFCT) resolve
    to the same nutrient_id.
    """
    __tablename__ = "nutrients"

    name: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    unit: Mapped[str] = mapped_column(String(20), nullable=False)  # g, mg, mcg, IU ...
    nutrient_type: Mapped[str] = mapped_column(Enum(*NUTRIENT_TYPES, name="nutrient_type"), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)

    food_links: Mapped[list["FoodNutrient"]] = relationship(back_populates="nutrient")
    rda_entries: Mapped[list["RecommendedDailyAllowance"]] = relationship(back_populates="nutrient")
    upper_limit_entries: Mapped[list["UpperLimit"]] = relationship(back_populates="nutrient")


class FoodNutrient(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Association table: amount of a given nutrient per 100g of a food.
    Standardizing on "per 100g" lets values from any source dataset
    be compared and combined without unit-conversion bugs downstream;
    per-serving amounts are derived at query time using ServingSize.
    """
    __tablename__ = "food_nutrients"
    __table_args__ = (
        UniqueConstraint("food_id", "nutrient_id", name="uq_food_nutrient"),
    )

    food_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="CASCADE"), nullable=False
    )
    nutrient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False
    )
    amount_per_100g: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)

    food: Mapped["Food"] = relationship(back_populates="nutrients")
    nutrient: Mapped["Nutrient"] = relationship(back_populates="food_links")


class ServingSize(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Human-readable portions ('1 cup chopped') mapped to gram weight."""
    __tablename__ = "serving_sizes"

    food_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="CASCADE"), nullable=False
    )
    description: Mapped[str] = mapped_column(String(150), nullable=False)
    unit_type: Mapped[str] = mapped_column(
        Enum("household_measure", "metric", "count", name="serving_unit_type"), nullable=False
    )
    gram_weight: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    food: Mapped["Food"] = relationship(back_populates="serving_sizes")
