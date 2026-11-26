"""
Minimal, intentionally shallow tables for capabilities the spec marks
as future work (Meal Plans, Progress Tracking — both now built on top
of this file's models in Phases 5/6). `User` was the same kind of
placeholder through Phase 6: identity only, no credentials, so other
future tables could carry a `user_id` foreign key without a later
migration rewrite. Phase 7 (Authentication and User Management) is
the first to give it real columns (`password_hash`, `is_active`,
`is_admin`) and real endpoints — see `services/auth/` and
`api/v1/routers/auth.py`. It stays in this file rather than moving to
its own module: relocating it is a pure rename with no behavioral
change, and the project's standing instruction is to avoid
non-essential rewrites of existing modules.
"""
import uuid
from datetime import date

from sqlalchemy import Boolean, Date, Enum, ForeignKey, Numeric, SmallInteger, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.infrastructure.db.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

MEAL_PLAN_STATUS = ("draft", "active", "completed", "archived")


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Real user identity and credentials (Phase 7). `password_hash`
    is always a PBKDF2-HMAC-SHA256 hash produced by
    `app.core.security.hash_password` — this model (and every layer
    above it) never sees or stores a plaintext password."""
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    display_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MealPlan(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "meal_plans"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    duration_days: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=7)
    status: Mapped[str] = mapped_column(Enum(*MEAL_PLAN_STATUS, name="meal_plan_status"), default="draft")

    items: Mapped[list["MealPlanItem"]] = relationship(back_populates="meal_plan", cascade="all, delete-orphan")


class MealPlanItem(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "meal_plan_items"

    meal_plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("meal_plans.id", ondelete="CASCADE"), nullable=False
    )
    food_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("foods.id", ondelete="RESTRICT"), nullable=False
    )
    day_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    meal_time: Mapped[str] = mapped_column(String(30), nullable=False)  # breakfast/lunch/dinner/snack
    quantity_grams: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)

    meal_plan: Mapped["MealPlan"] = relationship(back_populates="items")


class ProgressRecord(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A single tracked data point (e.g. one biomarker value from one
    report) used to chart trends over time."""
    __tablename__ = "progress_records"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    biomarker_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("blood_biomarkers.id", ondelete="CASCADE"), nullable=False
    )
    value: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False)
    recorded_at: Mapped[date] = mapped_column(Date, nullable=False)
