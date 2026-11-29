"""Add an optional property filter to alerts.

An alert with ``filter_property`` set only counts events whose
``properties[filter_property]`` equals ``filter_value`` (or does NOT equal
it when ``filter_negate`` is true).

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-29 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("alerts", sa.Column("filter_property", sa.Text(), nullable=True))
    op.add_column("alerts", sa.Column("filter_value", sa.Text(), nullable=True))
    op.add_column(
        "alerts",
        sa.Column("filter_negate", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("alerts", "filter_negate")
    op.drop_column("alerts", "filter_value")
    op.drop_column("alerts", "filter_property")
