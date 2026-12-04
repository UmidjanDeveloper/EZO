"""District projects read from a connected platform's statistics API

- district_projects.snapshot: the latest statistics read from a connected platform in
  the EZO statistics format (indicators and tables, numbers only, no personal data), e.g. the
  Xatirchi Bandlik platform's /api/ezo/stats. EZO answers "why is X behind" from it.

Revision ID: 0035
Revises: 0034
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("district_projects", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "snapshot",
                sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
                nullable=True,
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("district_projects", schema=None) as batch_op:
        batch_op.drop_column("snapshot")
