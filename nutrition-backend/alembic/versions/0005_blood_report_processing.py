"""phase 2 — blood report processing

Revision ID: 0005
Revises: 0004
Create Date: 2026-07-19

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BLOOD_REPORT_ENTRY_STATUS = postgresql.ENUM(
    "resolved", "unresolved_name", "unit_mismatch", "invalid_value",
    name="blood_report_entry_status", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    BLOOD_REPORT_ENTRY_STATUS.create(bind, checkfirst=True)

    op.create_table(
        "blood_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
            onupdate=sa.func.now(), nullable=False,
        ),
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("report_date", sa.Date(), nullable=False),
        sa.Column("source_label", sa.String(100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
    )
    op.create_index("ix_blood_reports_user_id", "blood_reports", ["user_id"])

    op.create_table(
        "blood_report_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
            onupdate=sa.func.now(), nullable=False,
        ),
        sa.Column(
            "blood_report_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("blood_reports.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column("raw_biomarker_name", sa.String(150), nullable=False),
        sa.Column("raw_value", sa.Numeric(12, 4), nullable=False),
        sa.Column("raw_unit", sa.String(20), nullable=True),
        sa.Column(
            "biomarker_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("blood_biomarkers.id", ondelete="SET NULL"), nullable=True,
        ),
        sa.Column("status", BLOOD_REPORT_ENTRY_STATUS, nullable=False),
        sa.Column("error_message", sa.String(500), nullable=True),
    )
    op.create_index("ix_blood_report_entries_blood_report_id", "blood_report_entries", ["blood_report_id"])


def downgrade() -> None:
    op.drop_index("ix_blood_report_entries_blood_report_id", table_name="blood_report_entries")
    op.drop_table("blood_report_entries")
    op.drop_index("ix_blood_reports_user_id", table_name="blood_reports")
    op.drop_table("blood_reports")

    bind = op.get_bind()
    BLOOD_REPORT_ENTRY_STATUS.drop(bind, checkfirst=True)