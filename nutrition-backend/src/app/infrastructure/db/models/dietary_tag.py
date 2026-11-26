"""
Dietary tags — a single extensible catalog covering allergens,
religious/lifestyle restrictions, pregnancy safety, and medical
contraindications, instead of one bespoke table per concern. The Food
Ranking Engine's hard-filter stage (see services/nutrition_intelligence
/ranking) reads this generically: "does this food carry any tag the
user's context excludes?" — adding a new restriction type (e.g. a new
allergen) is a data row, never a schema or filter-code change.
"""
import uuid

from sqlalchemy import Enum, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

TAG_CATEGORY = ("allergen", "religious", "lifestyle", "medical_contraindication", "pregnancy_safety")
TAG_PRESENCE = ("contains", "free_of", "certified")


class DietaryTag(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "dietary_tags"

    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)  # e.g. "gluten", "halal"
    category: Mapped[str] = mapped_column(Enum(*TAG_CATEGORY, name="tag_category"), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class FoodDietaryTag(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "food_dietary_tags"
    __table_args__ = (
        UniqueConstraint("food_id", "tag_id", name="uq_food_dietary_tag"),
    )

    food_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="CASCADE"), nullable=False
    )
    tag_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dietary_tags.id", ondelete="CASCADE"), nullable=False
    )
    # e.g. tag="gluten"+presence="contains" (allergen present) vs.
    # tag="halal"+presence="certified" (religious compliance claim).
    presence: Mapped[str] = mapped_column(Enum(*TAG_PRESENCE, name="tag_presence"), nullable=False)
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)

    food: Mapped["Food"] = relationship()  # noqa: F821
    tag: Mapped["DietaryTag"] = relationship()
