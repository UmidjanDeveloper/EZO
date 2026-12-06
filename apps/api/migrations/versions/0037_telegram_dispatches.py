"""Telegram dispatches (tasks and meeting notices with answers) and the owner's report chat

- dispatches: one owner message (task or meeting) sent to linked Telegram people;
- dispatch_deliveries: per person, what Telegram confirmed and their answer / decline reason;
- telegram_recipients.receives_reports: the owner's own chat for reports and decline notes.
- PostgreSQL: row level security on, no privileges for PUBLIC/anon/authenticated (Supabase
  data API); EZO's API is the only door.

Revision ID: 0037
Revises: 0036
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import ezo_api.db.base

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("dispatches", "dispatch_deliveries")


def upgrade() -> None:
    with op.batch_alter_table("telegram_recipients", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("receives_reports", sa.Boolean(), server_default=sa.false(), nullable=False)
        )

    op.create_table(
        "dispatches",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("when_text", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("voice", sa.String(length=16), nullable=False),
        sa.Column("voice_error", sa.String(length=200), nullable=False),
        sa.Column("sent_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.Column("updated_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('task','meeting')", name=op.f("ck_dispatches_kind")),
        sa.CheckConstraint(
            "status IN ('draft','sending','sent','partly_sent','failed','cancelled')",
            name=op.f("ck_dispatches_status"),
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_dispatches_conversation_id_conversations"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_dispatches_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dispatches")),
    )
    with op.batch_alter_table("dispatches", schema=None) as batch_op:
        batch_op.create_index("ix_dispatches_user_created", ["user_id", "created_at"], unique=False)

    op.create_table(
        "dispatch_deliveries",
        sa.Column("dispatch_id", sa.Uuid(), nullable=False),
        sa.Column("recipient_id", sa.Uuid(), nullable=True),
        sa.Column("label", sa.String(length=160), nullable=False),
        sa.Column("chat_id", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error", sa.String(length=300), nullable=False),
        sa.Column("text_message_id", sa.BigInteger(), nullable=True),
        sa.Column("voice_message_id", sa.BigInteger(), nullable=True),
        sa.Column("response", sa.String(length=16), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("awaiting_reason", sa.Boolean(), nullable=False),
        sa.Column("responded_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.Column("updated_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending','sent','failed')", name=op.f("ck_dispatch_deliveries_status")
        ),
        sa.CheckConstraint(
            "response IS NULL OR response IN ('attending','declined','accepted')",
            name=op.f("ck_dispatch_deliveries_response"),
        ),
        sa.ForeignKeyConstraint(
            ["dispatch_id"],
            ["dispatches.id"],
            name=op.f("fk_dispatch_deliveries_dispatch_id_dispatches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recipient_id"],
            ["telegram_recipients.id"],
            name=op.f("fk_dispatch_deliveries_recipient_id_telegram_recipients"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dispatch_deliveries")),
    )
    with op.batch_alter_table("dispatch_deliveries", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_dispatch_deliveries_dispatch_id"), ["dispatch_id"], unique=False
        )
        batch_op.create_index(
            "ix_dispatch_deliveries_chat", ["chat_id", "awaiting_reason"], unique=False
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
        for table in _TABLES:
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            for role in ["PUBLIC", *roles]:
                grantee = '"' + role + '"' if role != "PUBLIC" else "PUBLIC"
                op.execute(f"REVOKE ALL ON {table} FROM " + grantee)


def downgrade() -> None:
    with op.batch_alter_table("dispatch_deliveries", schema=None) as batch_op:
        batch_op.drop_index("ix_dispatch_deliveries_chat")
        batch_op.drop_index(batch_op.f("ix_dispatch_deliveries_dispatch_id"))
    op.drop_table("dispatch_deliveries")
    with op.batch_alter_table("dispatches", schema=None) as batch_op:
        batch_op.drop_index("ix_dispatches_user_created")
    op.drop_table("dispatches")
    with op.batch_alter_table("telegram_recipients", schema=None) as batch_op:
        batch_op.drop_column("receives_reports")
