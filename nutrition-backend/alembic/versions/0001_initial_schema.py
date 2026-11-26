"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-07-11

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Use the native postgresql.ENUM (not the generic cross-dialect sa.Enum)
# with create_type=False. Generic sa.Enum does not reliably propagate
# create_type to the native Postgres impl object it builds internally,
# which caused CREATE TYPE to fire a second time from op.create_table's
# column-level DDL event even though the type was already created
# explicitly below. postgresql.ENUM is the real type whose own
# _on_table_create honors create_type directly, so with create_type=False
# it never auto-creates — the only CREATE TYPE statements are the
# explicit, idempotent ones in upgrade()/downgrade() below.
GENDER_SCOPE = postgresql.ENUM(
    "male", "female", "any", name="gender_scope", create_type=False
)
NUTRIENT_TYPE = postgresql.ENUM(
    "macronutrient", "vitamin", "mineral", "trace_element", "other",
    name="nutrient_type", create_type=False,
)
MEAL_PLAN_STATUS = postgresql.ENUM(
    "draft", "active", "completed", "archived", name="meal_plan_status", create_type=False
)


def upgrade() -> None:
    # Idempotent raw SQL: safe even if a prior partial/failed run left
    # these types behind. DO blocks avoid psycopg.errors.DuplicateObject
    # since Postgres has no "CREATE TYPE IF NOT EXISTS".
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE gender_scope AS ENUM ('male', 'female', 'any');
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$;
    """)
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE nutrient_type AS ENUM
                ('macronutrient', 'vitamin', 'mineral', 'trace_element', 'other');
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$;
    """)
    op.execute("""
        DO $$ BEGIN
            CREATE TYPE meal_plan_status AS ENUM
                ('draft', 'active', 'completed', 'archived');
        EXCEPTION WHEN duplicate_object THEN NULL;
        END $$;
    """)

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("display_name", sa.String(150), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "food_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "parent_category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("food_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "foods",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("food_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("source_ref_id", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("source", "source_ref_id", name="uq_food_source_ref"),
    )
    op.create_index("ix_foods_name", "foods", ["name"])

    op.create_table(
        "nutrients",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False, unique=True),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("nutrient_type", NUTRIENT_TYPE, nullable=False),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "food_nutrients",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("food_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("foods.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nutrient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("amount_per_100g", sa.Numeric(12, 4), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("food_id", "nutrient_id", name="uq_food_nutrient"),
    )

    op.create_table(
        "serving_sizes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("food_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("foods.id", ondelete="CASCADE"), nullable=False),
        sa.Column("description", sa.String(150), nullable=False),
        sa.Column("gram_weight", sa.Numeric(10, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "blood_biomarkers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False, unique=True),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("panel", sa.String(100), nullable=True),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column(
            "related_nutrient_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("nutrients.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "reference_ranges",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("biomarker_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("blood_biomarkers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gender", GENDER_SCOPE, nullable=False),
        sa.Column("age_min_years", sa.SmallInteger(), nullable=False),
        sa.Column("age_max_years", sa.SmallInteger(), nullable=False),
        sa.Column("low_threshold", sa.Numeric(12, 4), nullable=False),
        sa.Column("high_threshold", sa.Numeric(12, 4), nullable=False),
        sa.Column("severely_low_threshold", sa.Numeric(12, 4), nullable=True),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "recommended_daily_allowances",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("nutrient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gender", GENDER_SCOPE, nullable=False),
        sa.Column("age_min_years", sa.SmallInteger(), nullable=False),
        sa.Column("age_max_years", sa.SmallInteger(), nullable=False),
        sa.Column("life_stage", sa.String(50), nullable=True),
        sa.Column("amount", sa.Numeric(12, 4), nullable=False),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "upper_limits",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("nutrient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("gender", GENDER_SCOPE, nullable=False),
        sa.Column("age_min_years", sa.SmallInteger(), nullable=False),
        sa.Column("age_max_years", sa.SmallInteger(), nullable=False),
        sa.Column("amount", sa.Numeric(12, 4), nullable=False),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "meal_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("duration_days", sa.SmallInteger(), nullable=False, server_default="7"),
        sa.Column("status", MEAL_PLAN_STATUS, nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "meal_plan_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("meal_plan_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("meal_plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("food_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("foods.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("day_number", sa.SmallInteger(), nullable=False),
        sa.Column("meal_time", sa.String(30), nullable=False),
        sa.Column("quantity_grams", sa.Numeric(10, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "progress_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("biomarker_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("blood_biomarkers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("value", sa.Numeric(12, 4), nullable=False),
        sa.Column("recorded_at", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("progress_records")
    op.drop_table("meal_plan_items")
    op.drop_table("meal_plans")
    op.drop_table("upper_limits")
    op.drop_table("recommended_daily_allowances")
    op.drop_table("reference_ranges")
    op.drop_table("blood_biomarkers")
    op.drop_table("serving_sizes")
    op.drop_table("food_nutrients")
    op.drop_table("nutrients")
    op.drop_index("ix_foods_name", table_name="foods")
    op.drop_table("foods")
    op.drop_table("food_categories")
    op.drop_table("users")

    op.execute("DROP TYPE IF EXISTS meal_plan_status")
    op.execute("DROP TYPE IF EXISTS nutrient_type")
    op.execute("DROP TYPE IF EXISTS gender_scope")