"""Profiles and account emails

- users: first_name, last_name, email_verified_at, avatar_updated_at;
- user_avatars: a person's profile picture (one row per user);
- email_codes: one-time sign-up confirmation and password reset links (SHA-256 only).
- PostgreSQL: row level security on, no privileges for PUBLIC/anon/authenticated (Supabase
  data API); EZO's API is the only door.

Revision ID: 0039
Revises: 0038
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import ezo_api.db.base

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UTC = ezo_api.db.base.UTCDateTime(timezone=True)


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(sa.Column("first_name", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("last_name", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("email_verified_at", UTC, nullable=True))
        batch_op.add_column(sa.Column("avatar_updated_at", UTC, nullable=True))

    op.create_table(
        "user_avatars",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("content_type", sa.String(length=20), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("updated_at", UTC, nullable=False),
        sa.CheckConstraint(
            "content_type IN ('image/png','image/jpeg','image/webp')",
            name=op.f("ck_user_avatars_content_type"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_avatars_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_user_avatars")),
    )
    op.create_table(
        "email_codes",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("purpose", sa.String(length=10), nullable=False),
        sa.Column("code_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_at", UTC, nullable=False),
        sa.Column("expires_at", UTC, nullable=False),
        sa.Column("used_at", UTC, nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("purpose IN ('verify','reset')", name=op.f("ck_email_codes_purpose")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_email_codes_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_email_codes")),
        sa.UniqueConstraint("code_sha256", name=op.f("uq_email_codes_code_sha256")),
    )
    op.create_index("ix_email_codes_user", "email_codes", ["user_id"])

    if op.get_bind().dialect.name == "postgresql":
        roles = (
            op.get_bind()
            .execute(
                sa.text("SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated')")
            )
            .scalars()
            .all()
        )
        for table in ("user_avatars", "email_codes"):
            op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
            for role in ["PUBLIC", *roles]:
                grantee = '"' + role + '"' if role != "PUBLIC" else "PUBLIC"
                op.execute(f"REVOKE ALL ON {table} FROM " + grantee)


def downgrade() -> None:
    op.drop_index("ix_email_codes_user", table_name="email_codes")
    op.drop_table("email_codes")
    op.drop_table("user_avatars")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("avatar_updated_at")
        batch_op.drop_column("email_verified_at")
        batch_op.drop_column("last_name")
        batch_op.drop_column("first_name")
