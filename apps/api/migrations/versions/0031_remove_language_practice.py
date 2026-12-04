"""remove language practice

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-04 10:51:01.582326
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Language practice (IELTS, coach/examiner, pronunciation) was removed from EZO.
    # Children first: mistakes reference turns; turns, mistakes, metrics and vocabulary
    # reference language_sessions (PostgreSQL refuses to drop a referenced table).
    for table in (
        "language_mistakes",
        "language_turns",
        "language_metrics",
        "language_vocabulary",
        "language_goals",
        "language_sessions",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table}")


def downgrade() -> None:
    # The feature and its code are gone; its practice data is not recreated.
    pass
