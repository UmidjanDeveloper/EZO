"""Memory versions and step-up checks for confidential data

- memories.history: earlier versions a memory replaced when a newer fact superseded it
  ("I live in Tashkent" → "I now live in Navoiy"), so an update can be seen and undone;
- step_up_grants: a short TOTP/password re-check bound to one sign-in token that opens
  confidential data (memory export, sensitive memories, voice profile) for a few minutes.
- PostgreSQL: row level security on, no privileges for PUBLIC/anon/authenticated.

Revision ID: 0043
Revises: 0042
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

import ezo_api.db.base

revision: str = "0043"
down_revision: str | None = "0042"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("memories", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "history",
                sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
                server_default="[]",
                nullable=False,
            )
        )
    op.create_table(
        "step_up_grants",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("session_sha256", sa.String(length=64), nullable=False),
        sa.Column("method", sa.String(length=16), nullable=False),
        sa.Column("created_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.Column("expires_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_step_up_grants_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_step_up_grants")),
    )
    with op.batch_alter_table("step_up_grants", schema=None) as batch_op:
        batch_op.create_index(
            "ix_step_up_grants_user_session", ["user_id", "session_sha256"], unique=False
        )

    if op.get_bind().dialect.name == "postgresql":
        roles = (
            op.get_bind()
            .execute(
                sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated')")
            )
            .scalars()
            .all()
        )
        op.execute("ALTER TABLE step_up_grants ENABLE ROW LEVEL SECURITY")
        for role in ["PUBLIC", *roles]:
            grantee = '"' + role + '"' if role != "PUBLIC" else "PUBLIC"
            op.execute("REVOKE ALL ON step_up_grants FROM " + grantee)


def downgrade() -> None:
    with op.batch_alter_table("step_up_grants", schema=None) as batch_op:
        batch_op.drop_index("ix_step_up_grants_user_session")
    op.drop_table("step_up_grants")
    with op.batch_alter_table("memories", schema=None) as batch_op:
        batch_op.drop_column("history")
