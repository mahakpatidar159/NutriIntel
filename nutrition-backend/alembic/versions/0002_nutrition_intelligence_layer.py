"""nutrition intelligence layer

Revision ID: 0002
Revises: 0001
Create Date: 2026-07-14

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MAPPING_DIRECTION = postgresql.ENUM(
    "low_indicates_deficiency", "high_indicates_excess", "bidirectional", name="mapping_direction", create_type=False)
SYMPTOM_SEVERITY = postgresql.ENUM("mild", "moderate", "severe", name="symptom_severity", create_type=False)
REFERENCE_SOURCE_TYPE = postgresql.ENUM(
    "peer_reviewed_journal", "government_guideline", "clinical_review", "other",
    name="reference_source_type", create_type=False)
SUBSTANCE_CATEGORY = postgresql.ENUM(
    "food_compound", "beverage_compound", "supplement", "drug", name="substance_category", create_type=False)
INTERACTION_TYPE = postgresql.ENUM("synergistic", "antagonistic", "neutral_caution", name="interaction_type", create_type=False)
TAG_CATEGORY = postgresql.ENUM(
    "allergen", "religious", "lifestyle", "medical_contraindication", "pregnancy_safety",
    name="tag_category", create_type=False)
TAG_PRESENCE = postgresql.ENUM("contains", "free_of", "certified", name="tag_presence", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    for enum in (
        MAPPING_DIRECTION, SYMPTOM_SEVERITY, REFERENCE_SOURCE_TYPE,
        SUBSTANCE_CATEGORY, INTERACTION_TYPE, TAG_CATEGORY, TAG_PRESENCE,
    ):
        enum.create(bind, checkfirst=True)

    op.create_table(
        "biomarker_nutrient_mappings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("biomarker_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("blood_biomarkers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nutrient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("direction", MAPPING_DIRECTION, nullable=False),
        sa.Column("inference_strength", sa.Numeric(3, 2), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("biomarker_id", "nutrient_id", name="uq_biomarker_nutrient"),
    )

    op.create_table(
        "nutrient_deficiency_symptoms",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("nutrient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("symptom", sa.String(200), nullable=False),
        sa.Column("severity", SYMPTOM_SEVERITY, nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "nutrient_excess_symptoms",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("nutrient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("symptom", sa.String(200), nullable=False),
        sa.Column("severity", SYMPTOM_SEVERITY, nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "nutrient_bioavailability_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("nutrient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("food_category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("food_categories.id", ondelete="SET NULL"), nullable=True),
        sa.Column("chemical_form", sa.String(100), nullable=True),
        sa.Column("bioavailability_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("absorption_notes", sa.Text(), nullable=True),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "scientific_references",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("citation", sa.Text(), nullable=False),
        sa.Column("url", sa.String(500), nullable=True),
        sa.Column("publisher", sa.String(200), nullable=True),
        sa.Column("publication_year", sa.SmallInteger(), nullable=True),
        sa.Column("source_type", REFERENCE_SOURCE_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "nutrient_references",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("nutrient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reference_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("scientific_references.id", ondelete="CASCADE"), nullable=False),
        sa.Column("note", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "substances",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False, unique=True),
        sa.Column("category", SUBSTANCE_CATEGORY, nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "nutrient_interactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("nutrient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("related_nutrient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=True),
        sa.Column("related_substance_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("substances.id", ondelete="CASCADE"), nullable=True),
        sa.Column("interaction_type", INTERACTION_TYPE, nullable=False),
        sa.Column("absorption_modifier_percent", sa.Numeric(5, 2), nullable=True),
        sa.Column("effect_description", sa.Text(), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "(related_nutrient_id IS NOT NULL) != (related_substance_id IS NOT NULL)",
            name="ck_interaction_exactly_one_target",
        ),
    )

    op.create_table(
        "dietary_tags",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("category", TAG_CATEGORY, nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "food_dietary_tags",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("food_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("foods.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tag_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("dietary_tags.id", ondelete="CASCADE"), nullable=False),
        sa.Column("presence", TAG_PRESENCE, nullable=False),
        sa.Column("note", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("food_id", "tag_id", name="uq_food_dietary_tag"),
    )


def downgrade() -> None:
    op.drop_table("food_dietary_tags")
    op.drop_table("dietary_tags")
    op.drop_table("nutrient_interactions")
    op.drop_table("substances")
    op.drop_table("nutrient_references")
    op.drop_table("scientific_references")
    op.drop_table("nutrient_bioavailability_profiles")
    op.drop_table("nutrient_excess_symptoms")
    op.drop_table("nutrient_deficiency_symptoms")
    op.drop_table("biomarker_nutrient_mappings")

    bind = op.get_bind()
    for enum in (
        TAG_PRESENCE, TAG_CATEGORY, INTERACTION_TYPE, SUBSTANCE_CATEGORY,
        REFERENCE_SOURCE_TYPE, SYMPTOM_SEVERITY, MAPPING_DIRECTION,
    ):
        enum.drop(bind, checkfirst=True)