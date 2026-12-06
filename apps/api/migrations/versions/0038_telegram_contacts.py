"""Telegram contacts: position, groups, phone, "requested" state and the shared invite link

- telegram_recipients: label up to 160 characters (full names), position, groups (JSON list),
  phone (998XXXXXXXXX) with an index, and the "requested" state for a number that shared
  itself through the invite link but is not on the owner's list;
- telegram_invites: the owner's one shared bot link (its code links nobody by itself).
- dispatches: a "question" kind ("why was the task not done?") whose written answers are
  stored as the "answered" response, and the meeting place.
- PostgreSQL: row level security on, no privileges for PUBLIC/anon/authenticated (Supabase
  data API); EZO's API is the only door.

Revision ID: 0038
Revises: 0037
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

import ezo_api.db.base

revision: str = "0038"
down_revision: str | None = "0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("telegram_recipients", schema=None) as batch_op:
        batch_op.alter_column(
            "label", existing_type=sa.String(length=60), type_=sa.String(length=160)
        )
        batch_op.add_column(
            sa.Column("position", sa.String(length=160), server_default="", nullable=False)
        )
        batch_op.add_column(
            sa.Column(
                "groups",
                sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
                server_default=sa.text("'[]'"),
                nullable=False,
            )
        )
        batch_op.add_column(sa.Column("phone", sa.String(length=16), nullable=True))
        batch_op.create_index("ix_telegram_recipients_user_phone", ["user_id", "phone"])
        batch_op.drop_constraint("status", type_="check")
        batch_op.create_check_constraint(
            "status", "status IN ('pending','requested','verified','revoked')"
        )

    with op.batch_alter_table("dispatches", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("place", sa.String(length=200), server_default="", nullable=False)
        )
        batch_op.drop_constraint("kind", type_="check")
        batch_op.create_check_constraint("kind", "kind IN ('task','meeting','question')")
    with op.batch_alter_table("dispatch_deliveries", schema=None) as batch_op:
        batch_op.drop_constraint("response", type_="check")
        batch_op.create_check_constraint(
            "response",
            "response IS NULL OR response IN ('attending','declined','accepted','answered')",
        )

    op.create_table(
        "telegram_invites",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.Column("updated_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_telegram_invites_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_telegram_invites")),
        sa.UniqueConstraint("code", name=op.f("uq_telegram_invites_code")),
        sa.UniqueConstraint("user_id", name=op.f("uq_telegram_invites_user_id")),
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
        op.execute("ALTER TABLE telegram_invites ENABLE ROW LEVEL SECURITY")
        for role in ["PUBLIC", *roles]:
            grantee = '"' + role + '"' if role != "PUBLIC" else "PUBLIC"
            op.execute("REVOKE ALL ON telegram_invites FROM " + grantee)


def downgrade() -> None:
    op.drop_table("telegram_invites")
    op.execute("DELETE FROM dispatches WHERE kind = 'question'")
    op.execute("UPDATE dispatch_deliveries SET response = NULL WHERE response = 'answered'")
    with op.batch_alter_table("dispatch_deliveries", schema=None) as batch_op:
        batch_op.drop_constraint("response", type_="check")
        batch_op.create_check_constraint(
            "response", "response IS NULL OR response IN ('attending','declined','accepted')"
        )
    with op.batch_alter_table("dispatches", schema=None) as batch_op:
        batch_op.drop_constraint("kind", type_="check")
        batch_op.create_check_constraint("kind", "kind IN ('task','meeting')")
        batch_op.drop_column("place")
    op.execute("DELETE FROM telegram_recipients WHERE status = 'requested'")
    with op.batch_alter_table("telegram_recipients", schema=None) as batch_op:
        batch_op.drop_constraint("status", type_="check")
        batch_op.create_check_constraint("status", "status IN ('pending','verified','revoked')")
        batch_op.drop_index("ix_telegram_recipients_user_phone")
        batch_op.drop_column("phone")
        batch_op.drop_column("groups")
        batch_op.drop_column("position")
        batch_op.alter_column(
            "label", existing_type=sa.String(length=160), type_=sa.String(length=60)
        )
