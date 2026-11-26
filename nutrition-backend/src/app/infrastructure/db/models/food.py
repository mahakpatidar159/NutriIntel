import uuid

from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import (
    SourceProvenanceMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
)


class FoodCategory(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Self-referencing category tree, e.g.
    Vegetables -> Leafy Greens -> Spinach-type.
    Lets USDA's flat category list and IFCT's regional grouping
    both map onto the same hierarchy.
    """
    __tablename__ = "food_categories"

    name: Mapped[str] = mapped_column(String(150), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    parent_category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("food_categories.id", ondelete="SET NULL"), nullable=True
    )

    parent: Mapped["FoodCategory | None"] = relationship(
        remote_side="FoodCategory.id", back_populates="children"
    )
    children: Mapped[list["FoodCategory"]] = relationship(back_populates="parent")
    foods: Mapped[list["Food"]] = relationship(back_populates="category")


class Food(Base, UUIDPrimaryKeyMixin, TimestampMixin, SourceProvenanceMixin):
    """
    Canonical food item. `source` + `source_ref_id` (from
    SourceProvenanceMixin) identify which dataset a row came from
    (e.g. source="usda_fdc", source_ref_id="<FDC ID>"), which is what
    lets the ingestion pipeline upsert idempotently.
    """
    __tablename__ = "foods"
    __table_args__ = (
        UniqueConstraint("source", "source_ref_id", name="uq_food_source_ref"),
    )

    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("food_categories.id", ondelete="SET NULL"), nullable=True
    )
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    category: Mapped["FoodCategory | None"] = relationship(back_populates="foods")
    nutrients: Mapped[list["FoodNutrient"]] = relationship(
        back_populates="food", cascade="all, delete-orphan"
    )
    serving_sizes: Mapped[list["ServingSize"]] = relationship(
        back_populates="food", cascade="all, delete-orphan"
    )
