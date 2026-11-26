"""phase 7 — authentication and user management

Revision ID: 0006
Revises: 0005
Create Date: 2026-07-21

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # `users` has existed since 0001 as an identity-only placeholder
    # (email + display_name) with no registration path anywhere in
    # the codebase before this phase — so this migration assumes the
    # table has zero real rows in any deployment of this project to
    # date. If that assumption doesn't hold (e.g. rows were inserted
    # by hand for FK-testing), `password_hash` below would need a
    # backfill step first; this migration does not attempt to guess
    # one.
    op.add_column("users", sa.Column("password_hash", sa.String(255), nullable=False, server_default=""))
    op.alter_column("users", "password_hash", server_default=None)

    op.add_column(
        "users", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true())
    )
    op.add_column(
        "users", sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false())
    )


def downgrade() -> None:
    op.drop_column("users", "is_admin")
    op.drop_column("users", "is_active")
    op.drop_column("users", "password_hash")
