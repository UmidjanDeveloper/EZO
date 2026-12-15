"""Xatirchi digital twin: dated, sourced figures per mahalla and the objects in each

- area_observations: one figure (unemployment, poverty, tax arrears, population, employment)
  for one mahalla on one reporting date, with its source; the history is the rows over time;
- area_features: a school, kindergarten, clinic, gas line … in a mahalla, with its state.
- PostgreSQL: row level security on, no privileges for PUBLIC/anon/authenticated (Supabase
  data API); EZO's API is the only door.

Revision ID: 0042
Revises: 0041
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

import ezo_api.db.base

revision: str = "0042"
down_revision: str | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("area_observations", "area_features")


def upgrade() -> None:
    op.create_table(
        "area_observations",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("area", sa.String(length=80), nullable=False),
        sa.Column("indicator", sa.String(length=24), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("observed_on", sa.Date(), nullable=False),
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.Column("updated_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "indicator IN ('unemployment','poverty','tax_arrears','population','employment')",
            name=op.f("ck_area_observations_indicator"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_area_observations_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_area_observations")),
        sa.UniqueConstraint(
            "user_id",
            "area",
            "indicator",
            "observed_on",
            name=op.f("uq_area_observations_user_id"),
        ),
    )
    with op.batch_alter_table("area_observations", schema=None) as batch_op:
        batch_op.create_index(
            "ix_area_observations_user_indicator", ["user_id", "indicator"], unique=False
        )

    op.create_table(
        "area_features",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("area", sa.String(length=80), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=False),
        sa.Column("source", sa.String(length=120), nullable=False),
        sa.Column("observed_on", sa.Date(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.Column("updated_at", ezo_api.db.base.UTCDateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "kind IN ('school','kindergarten','hospital','clinic','construction','power',"
            "'gas','water','road')",
            name=op.f("ck_area_features_kind"),
        ),
        sa.CheckConstraint(
            "status IN ('ok','problem','building')", name=op.f("ck_area_features_status")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_area_features_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_area_features")),
        sa.UniqueConstraint(
            "user_id", "area", "kind", "name", name=op.f("uq_area_features_user_id")
        ),
    )
    with op.batch_alter_table("area_features", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_area_features_user_id"), ["user_id"], unique=False)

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
    with op.batch_alter_table("area_features", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_area_features_user_id"))
    op.drop_table("area_features")
    with op.batch_alter_table("area_observations", schema=None) as batch_op:
        batch_op.drop_index("ix_area_observations_user_indicator")
    op.drop_table("area_observations")
