"""Jadval: the hokim's morning brief is a job kind.

Revision ID: 0040
Revises: 0039
"""

from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None

OLD = "'weekly_report','monthly_report','deadline_digest','district_sync','lexuz_recheck'"


def upgrade() -> None:
    with op.batch_alter_table("scheduled_jobs", schema=None) as batch_op:
        batch_op.drop_constraint(op.f("ck_scheduled_jobs_kind"), type_="check")
        batch_op.create_check_constraint(
            op.f("ck_scheduled_jobs_kind"), f"kind IN ({OLD},'morning_brief')"
        )


def downgrade() -> None:
    # Fails (rather than silently deleting jobs) if morning briefs exist.
    with op.batch_alter_table("scheduled_jobs", schema=None) as batch_op:
        batch_op.drop_constraint(op.f("ck_scheduled_jobs_kind"), type_="check")
        batch_op.create_check_constraint(op.f("ck_scheduled_jobs_kind"), f"kind IN ({OLD})")
