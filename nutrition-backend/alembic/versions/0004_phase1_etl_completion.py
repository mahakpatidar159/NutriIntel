"""phase 1 etl completion — real dataset integration fixes

Revision ID: 0004
Revises: 0003
Create Date: 2026-07-18

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Real deficiency/toxicity symptom text (NIH-ODS-derived) exceeds
    # the original 200-char assumption.
    op.alter_column("nutrient_deficiency_symptoms", "symptom", type_=sa.String(500))
    op.alter_column("nutrient_excess_symptoms", "symptom", type_=sa.String(500))

    # Real interaction citation strings ("NIH Office of Dietary
    # Supplements — Iron: Fact Sheet for Health Professionals") exceed
    # the original 50-char short-code assumption.
    op.alter_column("nutrient_interactions", "source", type_=sa.String(255))
    op.alter_column("drug_food_interactions", "source", type_=sa.String(255))

    # ICMR-NIN reports distinct RDA values per physical activity level
    # (sedentary/moderate/heavy) — genuinely missing dimension.
    op.add_column("recommended_daily_allowances", sa.Column("activity_level", sa.String(20), nullable=True))
    op.add_column(
        "recommended_daily_allowances",
        sa.Column(
            "knowledge_source_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True,
        ),
    )

    # ICMR-NIN reports a distinct UL for pregnancy/lactation in some
    # nutrients — mirrors RDA's existing life_stage field.
    op.add_column("upper_limits", sa.Column("life_stage", sa.String(50), nullable=True))
    op.add_column(
        "upper_limits",
        sa.Column(
            "knowledge_source_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("knowledge_sources.id", ondelete="SET NULL"), nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("upper_limits", "knowledge_source_id")
    op.drop_column("upper_limits", "life_stage")
    op.drop_column("recommended_daily_allowances", "knowledge_source_id")
    op.drop_column("recommended_daily_allowances", "activity_level")
    op.alter_column("drug_food_interactions", "source", type_=sa.String(50))
    op.alter_column("nutrient_interactions", "source", type_=sa.String(50))
    op.alter_column("nutrient_excess_symptoms", "symptom", type_=sa.String(200))
    op.alter_column("nutrient_deficiency_symptoms", "symptom", type_=sa.String(200))
