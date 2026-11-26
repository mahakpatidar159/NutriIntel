"""fix knowledge registry so dataset imports can actually persist

Found by running the full import sequence against a live Postgres with the
real datasets for the first time (previously only statically reviewed):

1. The Postgres enum `dataset_name` lacked 'recommended_daily_allowances'
   and 'upper_limits' — the ICMR RDA/UL importers pass those names, so
   every run crashed with `invalid input value for enum dataset_name`.
2. `knowledge_import_batches.knowledge_source_id` was NOT NULL, yet every
   importer's `_start_batch` documents (and implements) "proceed without
   structured provenance if the dataset/version isn't registered" by
   passing None -> IntegrityError on 7 of 9 importers. Made nullable and
   added `dataset_name` so an unsourced batch is still identifiable.
3. Adds 'biomarker_catalog' for the new biomarker catalog importer
   (no code path previously created BloodBiomarker rows at all).

Revision ID: 0007
Revises: 0006
Create Date: 2026-07-22
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NEW_ENUM_VALUES = ("recommended_daily_allowances", "upper_limits", "biomarker_catalog")


def upgrade() -> None:
    # ALTER TYPE ... ADD VALUE cannot be used in the same transaction as
    # the new value, so run it in autocommit mode.
    with op.get_context().autocommit_block():
        for value in NEW_ENUM_VALUES:
            op.execute(f"ALTER TYPE dataset_name ADD VALUE IF NOT EXISTS '{value}'")

    op.alter_column("knowledge_import_batches", "knowledge_source_id", nullable=True)
    op.add_column("knowledge_import_batches", sa.Column("dataset_name", sa.String(100), nullable=True))


def downgrade() -> None:
    # Postgres cannot drop enum values; the three added values are left in
    # place (harmless). Batches without a source can't satisfy NOT NULL.
    op.execute("DELETE FROM knowledge_import_batches WHERE knowledge_source_id IS NULL")
    op.drop_column("knowledge_import_batches", "dataset_name")
    op.alter_column("knowledge_import_batches", "knowledge_source_id", nullable=False)
