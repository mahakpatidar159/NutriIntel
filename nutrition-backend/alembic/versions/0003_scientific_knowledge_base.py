"""scientific knowledge base datasets

Revision ID: 0003
Revises: 0002
Create Date: 2026-07-17

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

DATASET_NAME = postgresql.ENUM(
    "biomarker_reference_ranges", "biomarker_nutrient_mapping", "serving_sizes",
    "food_interactions", "drug_food_interactions", "deficiency_symptoms",
    "toxicity_symptoms", "disease_nutrition_rules", "food_aliases",
    "usda_fdc", "ifct", "who_guidelines", "nih_ods", "other",
    name="dataset_name", create_type=False)
IMPORT_BATCH_STATUS = postgresql.ENUM("pending", "success", "partial_failure", "failed", name="import_batch_status", create_type=False)
FOOD_INTERACTION_TYPE = postgresql.ENUM("synergistic", "antagonistic", "neutral_caution", name="food_interaction_type", create_type=False)
CLINICAL_SEVERITY = postgresql.ENUM("contraindicated", "serious", "moderate", "minor", name="clinical_severity", create_type=False)
NUTRIENT_RULE_TYPE = postgresql.ENUM("limit", "increase", "avoid", "monitor", name="nutrient_rule_type", create_type=False)
FOOD_RULE_TYPE = postgresql.ENUM("avoid", "limit", "encourage", name="food_rule_type", create_type=False)
RULE_SEVERITY = postgresql.ENUM("critical", "advisory", name="rule_severity", create_type=False)
ALIAS_TYPE = postgresql.ENUM(
    "synonym", "regional_name", "scientific_name", "brand_name", "common_misspelling", name="alias_type", create_type=False)
SERVING_UNIT_TYPE = postgresql.ENUM("household_measure", "metric", "count", name="serving_unit_type", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    for enum in (
        DATASET_NAME, IMPORT_BATCH_STATUS, FOOD_INTERACTION_TYPE, CLINICAL_SEVERITY,
        NUTRIENT_RULE_TYPE, FOOD_RULE_TYPE, RULE_SEVERITY, ALIAS_TYPE, SERVING_UNIT_TYPE,
    ):
        enum.create(bind, checkfirst=True)

    # --- Task 10: Knowledge Registry ---
    op.create_table(
        "knowledge_sources",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("dataset_name", DATASET_NAME, nullable=False),
        sa.Column("publisher", sa.String(200), nullable=False),
        sa.Column("version_label", sa.String(100), nullable=False),
        sa.Column("source_url", sa.String(500), nullable=True),
        sa.Column("license", sa.String(200), nullable=True),
        sa.Column("retrieved_date", sa.Date(), nullable=True),
        sa.Column("checksum", sa.String(128), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "knowledge_import_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("knowledge_source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("knowledge_sources.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", IMPORT_BATCH_STATUS, nullable=False),
        sa.Column("rows_read", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_loaded", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rows_failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("imported_by", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    # --- Task 4: Food Interactions ---
    op.create_table(
        "food_interactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("food_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("foods.id", ondelete="CASCADE"), nullable=False),
        sa.Column("interacting_food_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("foods.id", ondelete="CASCADE"), nullable=True),
        sa.Column("interacting_substance_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("substances.id", ondelete="CASCADE"), nullable=True),
        sa.Column("interaction_type", FOOD_INTERACTION_TYPE, nullable=False),
        sa.Column("mechanism", sa.Text(), nullable=True),
        sa.Column("effect_description", sa.Text(), nullable=False),
        sa.Column("net_effect_percent", sa.Numeric(5, 2), nullable=True),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("knowledge_source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "(interacting_food_id IS NOT NULL) != (interacting_substance_id IS NOT NULL)",
            name="ck_food_interaction_exactly_one_target",
        ),
        sa.CheckConstraint("food_id != interacting_food_id", name="ck_food_interaction_not_self"),
    )

    # --- Task 5: Drug-Food Interactions ---
    op.create_table(
        "drug_food_interactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("drug_substance_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("substances.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nutrient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=True),
        sa.Column("food_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("foods.id", ondelete="CASCADE"), nullable=True),
        sa.Column("food_category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("food_categories.id", ondelete="CASCADE"), nullable=True),
        sa.Column("severity", CLINICAL_SEVERITY, nullable=False),
        sa.Column("mechanism", sa.Text(), nullable=True),
        sa.Column("effect_description", sa.Text(), nullable=False),
        sa.Column("clinical_recommendation", sa.Text(), nullable=True),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("knowledge_source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "num_nonnulls(nutrient_id, food_id, food_category_id) = 1",
            name="ck_drug_food_interaction_exactly_one_target",
        ),
    )

    # --- Task 8: Disease-specific Nutrition Rules ---
    op.create_table(
        "medical_conditions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(150), nullable=False, unique=True),
        sa.Column("icd10_code", sa.String(10), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "condition_nutrient_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("condition_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("medical_conditions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("nutrient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("nutrients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rule_type", NUTRIENT_RULE_TYPE, nullable=False),
        sa.Column("max_amount", sa.Numeric(12, 4), nullable=True),
        sa.Column("min_amount", sa.Numeric(12, 4), nullable=True),
        sa.Column("unit", sa.String(20), nullable=True),
        sa.Column("severity", RULE_SEVERITY, nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("knowledge_source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "condition_food_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("condition_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("medical_conditions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("food_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("foods.id", ondelete="CASCADE"), nullable=True),
        sa.Column("food_category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("food_categories.id", ondelete="CASCADE"), nullable=True),
        sa.Column("rule_type", FOOD_RULE_TYPE, nullable=False),
        sa.Column("severity", RULE_SEVERITY, nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("knowledge_source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "(food_id IS NOT NULL) != (food_category_id IS NOT NULL)",
            name="ck_condition_food_rule_exactly_one_target",
        ),
    )

    # --- Task 9: Food Aliases ---
    op.create_table(
        "food_aliases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("food_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("foods.id", ondelete="CASCADE"), nullable=False),
        sa.Column("alias_name", sa.String(255), nullable=False),
        sa.Column("alias_type", ALIAS_TYPE, nullable=False),
        sa.Column("language_code", sa.String(10), nullable=True),
        sa.Column("region_code", sa.String(10), nullable=True),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("knowledge_source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_food_aliases_alias_name", "food_aliases", ["alias_name"])

    # --- Retrofit: structured provenance (knowledge_source_id) on
    # existing reference-data tables from earlier phases ---
    for table in (
        "reference_ranges", "biomarker_nutrient_mappings", "nutrient_deficiency_symptoms",
        "nutrient_excess_symptoms", "nutrient_interactions",
    ):
        op.add_column(
            table,
            sa.Column(
                "knowledge_source_id", postgresql.UUID(as_uuid=True),
                sa.ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True,
            ),
        )

    # --- Retrofit: Task 3 (Serving Size Database) hardening ---
    # New NOT NULL columns on an existing table get a server_default
    # so any pre-existing rows remain valid; new inserts should
    # supply real values (the default is a safety net, not intended
    # long-term data).
    op.add_column(
        "serving_sizes",
        sa.Column("unit_type", SERVING_UNIT_TYPE, nullable=False, server_default="household_measure"),
    )
    op.add_column(
        "serving_sizes",
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "serving_sizes",
        sa.Column("source", sa.String(50), nullable=False, server_default="unknown"),
    )
    op.add_column(
        "serving_sizes",
        sa.Column(
            "knowledge_source_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("serving_sizes", "knowledge_source_id")
    op.drop_column("serving_sizes", "source")
    op.drop_column("serving_sizes", "is_default")
    op.drop_column("serving_sizes", "unit_type")

    for table in (
        "reference_ranges", "biomarker_nutrient_mappings", "nutrient_deficiency_symptoms",
        "nutrient_excess_symptoms", "nutrient_interactions",
    ):
        op.drop_column(table, "knowledge_source_id")

    op.drop_index("ix_food_aliases_alias_name", table_name="food_aliases")
    op.drop_table("food_aliases")
    op.drop_table("condition_food_rules")
    op.drop_table("condition_nutrient_rules")
    op.drop_table("medical_conditions")
    op.drop_table("drug_food_interactions")
    op.drop_table("food_interactions")
    op.drop_table("knowledge_import_batches")
    op.drop_table("knowledge_sources")

    bind = op.get_bind()
    for enum in (
        SERVING_UNIT_TYPE, ALIAS_TYPE, RULE_SEVERITY, FOOD_RULE_TYPE, NUTRIENT_RULE_TYPE,
        CLINICAL_SEVERITY, FOOD_INTERACTION_TYPE, IMPORT_BATCH_STATUS, DATASET_NAME,
    ):
        enum.drop(bind, checkfirst=True)