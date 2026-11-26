"""
Task 9 (this phase): Food Aliases dataset.

Different sources name the same food differently (USDA "Spinach, raw"
vs. IFCT "Palak" vs. a colloquial "Aubergine"/"Eggplant"/"Brinjal"
split by region/language). This table is a lookup the ingestion
pipeline's future fuzzy-matching step can use to resolve an
unfamiliar name from a new source to an existing canonical `Food` row
instead of creating a duplicate — and it's independently useful for
food search. It intentionally does not replace `Food.name`
(the canonical/display name); aliases are additional lookup keys.
"""
import uuid

from sqlalchemy import Enum, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

ALIAS_TYPE = ("synonym", "regional_name", "scientific_name", "brand_name", "common_misspelling")


class FoodAlias(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "food_aliases"

    food_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="CASCADE"), nullable=False
    )
    alias_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    alias_type: Mapped[str] = mapped_column(Enum(*ALIAS_TYPE, name="alias_type"), nullable=False)
    language_code: Mapped[str | None] = mapped_column(String(10), nullable=True)  # ISO 639-1, e.g. "hi", "en"
    region_code: Mapped[str | None] = mapped_column(String(10), nullable=True)  # ISO 3166-1, e.g. "IN", "US"
    source: Mapped[str] = mapped_column(String(50), nullable=False)
    knowledge_source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True
    )

    food: Mapped["Food"] = relationship()  # noqa: F821
