"""Roles (admin / hokim / xodim) and self sign-up awaiting approval

- users.status gains 'pending': a self-registered employee waits for the admin or the
  hokim to approve them, and cannot sign in until then.
- users.role is limited to 'user' (xodim), 'hokim' and 'super_admin' (admin).

Revision ID: 0033
Revises: 0032
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_constraint("status", type_="check")
        batch_op.create_check_constraint("status", "status IN ('active','disabled','pending')")
        batch_op.create_check_constraint("role", "role IN ('user','hokim','super_admin')")


def downgrade() -> None:
    op.execute("UPDATE users SET status = 'disabled' WHERE status = 'pending'")
    op.execute("UPDATE users SET role = 'user' WHERE role = 'hokim'")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_constraint("role", type_="check")
        batch_op.drop_constraint("status", type_="check")
        batch_op.create_check_constraint("status", "status IN ('active','disabled')")
