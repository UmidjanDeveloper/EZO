"""Durable research missions (research → sourced report → presentation)

- research_missions: one row per mission; finished stages are stored in `state` so a
  mission resumes after a restart; (user_id, idempotency_key) is unique.
- PostgreSQL: no privileges for PUBLIC/anon/authenticated (Supabase data API).

Revision ID: 0036
Revises: 0035
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

import ezo_api.db.base

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "research_missions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("stage", sa.String(length=16), nullable=False),
        sa.Column(
            "state",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "stage_errors",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("cancel_requested", sa.Boolean(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("lease_until", ezo_api.db.base.UTCDateTime(timezone=True), nullable=True),
        sa.Column("finished_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.Column("updated_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "stage IN ('research','report','presentation','done')",
            name=op.f("ck_research_missions_stage"),
        ),
        sa.CheckConstraint(
            "status IN ('queued','running','completed','failed','cancelled')",
            name=op.f("ck_research_missions_status"),
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_research_missions_conversation_id_conversations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_research_missions_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_research_missions")),
        sa.UniqueConstraint(
            "user_id", "idempotency_key", name=op.f("uq_research_missions_user_id")
        ),
    )
    with op.batch_alter_table("research_missions", schema=None) as batch_op:
        batch_op.create_index(
            "ix_research_missions_status_updated", ["status", "updated_at"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_research_missions_user_id"), ["user_id"], unique=False)
    if op.get_bind().dialect.name == "postgresql":
        # Supabase's data API roles never see this table (EZO's API is the only door).
        roles = (
            op.get_bind()
            .execute(
                sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated')")
            )
            .scalars()
            .all()
        )
        for role in ["PUBLIC", *roles]:
            grantee = '"' + role + '"' if role != "PUBLIC" else "PUBLIC"
            op.execute("REVOKE ALL ON research_missions FROM " + grantee)


def downgrade() -> None:
    with op.batch_alter_table("research_missions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_research_missions_user_id"))
        batch_op.drop_index("ix_research_missions_status_updated")

    op.drop_table("research_missions")
