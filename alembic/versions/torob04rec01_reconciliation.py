"""Install durable reconciliation cursor and public-payload fingerprints.

Revision ID: torob04rec01
Revises: torob03cap01
"""

import sqlalchemy as sa
from alembic import op

revision = "torob04rec01"
down_revision = "torob03cap01"
branch_labels = None
depends_on = None


def _timestamps():
    return (
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def upgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.create_table(
        "torob_reconcile_state",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("cursor", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_scan_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_completed_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.CheckConstraint("id = 1 AND cursor >= 0", name="ck_torob_reconcile_state_singleton"),
    )
    op.execute("INSERT INTO public.torob_reconcile_state (id) VALUES (1)")
    op.create_table(
        "torob_reconcile_snapshot",
        sa.Column("product_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("slug", sa.String(255), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("product_id > 0 AND length(fingerprint) = 64", name="ck_torob_reconcile_snapshot_valid"),
    )


def downgrade() -> None:
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("LOCK TABLE public.torob_reconcile_state, public.torob_reconcile_snapshot IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM public.torob_reconcile_snapshot)
             OR EXISTS (SELECT 1 FROM public.torob_reconcile_state WHERE cursor <> 0 OR last_completed_at IS NOT NULL)
          THEN RAISE EXCEPTION 'Cannot downgrade Torob reconciliation: scan history exists';
          END IF;
        END $$;
    """)
    op.drop_table("torob_reconcile_snapshot")
    op.drop_table("torob_reconcile_state")
