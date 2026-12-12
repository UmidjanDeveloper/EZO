"""Single-use time steps for managed two-factor sign-ins."""

import sqlalchemy as sa
from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "used_totp",
        sa.Column(
            "user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("counter", sa.Integer(), primary_key=True),
    )

    if op.get_bind().dialect.name == "postgresql":
        op.execute("ALTER TABLE used_totp ENABLE ROW LEVEL SECURITY")
        op.execute("REVOKE ALL ON used_totp FROM PUBLIC")
        for role in ("anon", "authenticated"):
            if op.get_bind().scalar(
                sa.text("SELECT 1 FROM pg_roles WHERE rolname=:role"), {"role": role}
            ):
                op.execute(f'REVOKE ALL ON used_totp FROM "{role}"')


def downgrade() -> None:
    op.drop_table("used_totp")
