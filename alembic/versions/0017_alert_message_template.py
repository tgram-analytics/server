"""Add an optional message template to alerts.

When ``message_template`` is set, the Telegram notification shows the
template with ``{key}`` placeholders filled from the event's properties,
instead of listing every property.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-14 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("alerts", sa.Column("message_template", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("alerts", "message_template")
