"""remember gender/age on each blood report

Classification of a report depends on the person's gender and age, and the
API used to make the caller re-supply them every time a saved report was
reopened. Store the values the report was submitted with. Nullable: reports
created before this migration have no stored demographics, so the API falls
back to caller-supplied values for those.

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-26
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("blood_reports", sa.Column("gender", sa.String(10), nullable=True))
    op.add_column("blood_reports", sa.Column("age_years", sa.Integer(), nullable=True))
    # list-my-reports query is `WHERE user_id = ? ORDER BY report_date DESC`
    op.create_index("ix_blood_reports_user_id_report_date", "blood_reports", ["user_id", "report_date"])


def downgrade() -> None:
    op.drop_index("ix_blood_reports_user_id_report_date", table_name="blood_reports")
    op.drop_column("blood_reports", "age_years")
    op.drop_column("blood_reports", "gender")
