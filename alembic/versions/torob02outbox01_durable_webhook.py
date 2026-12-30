"""Add dormant durable Torob notification outbox and shop-wide dispatch gate.

Revision ID: torob02outbox01
Revises: rbac02role01
"""

import sqlalchemy as sa
from alembic import op

revision = "torob02outbox01"
down_revision = "rbac02role01"
branch_labels = None
depends_on = None


def _timestamps():
    return (
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def upgrade() -> None:
    op.create_table(
        "torob_outbox",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("page_url", sa.String(1500), nullable=False),
        sa.Column("revision", sa.BigInteger(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("lease_token", sa.String(36)),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("last_error", sa.String(64)),
        *_timestamps(),
        sa.UniqueConstraint("product_id", "page_url", name="uq_torob_outbox_product_url"),
        sa.CheckConstraint("product_id > 0 AND revision > 0 AND attempts >= 0", name="ck_torob_outbox_counters"),
        sa.CheckConstraint("status IN ('pending','leased','accepted','dead')", name="ck_torob_outbox_status"),
        sa.CheckConstraint(
            "(status = 'leased' AND lease_token IS NOT NULL AND lease_until IS NOT NULL) OR "
            "(status <> 'leased' AND lease_token IS NULL AND lease_until IS NULL)",
            name="ck_torob_outbox_lease",
        ),
    )
    op.create_index("ix_torob_outbox_due", "torob_outbox", ["status", "next_attempt_at", "id"])
    op.create_index("ix_torob_outbox_lease_until", "torob_outbox", ["status", "lease_until"])
    op.create_table(
        "torob_dispatch_gate",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("next_send_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("lease_token", sa.String(36)),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("paused_reason", sa.String(64)),
        *_timestamps(),
        sa.CheckConstraint("id = 1", name="ck_torob_dispatch_gate_singleton"),
        sa.CheckConstraint(
            "(lease_token IS NULL AND lease_until IS NULL) OR "
            "(lease_token IS NOT NULL AND lease_until IS NOT NULL)",
            name="ck_torob_dispatch_gate_lease",
        ),
    )
    op.execute("INSERT INTO torob_dispatch_gate (id) VALUES (1)")


def downgrade() -> None:
    # Preserve pending/accepted history rather than silently deleting it.
    op.execute("LOCK TABLE torob_outbox IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM torob_outbox) THEN
                RAISE EXCEPTION 'Cannot downgrade Torob outbox: notification history exists';
            END IF;
        END $$;
    """)
    op.drop_table("torob_dispatch_gate")
    op.drop_index("ix_torob_outbox_lease_until", table_name="torob_outbox")
    op.drop_index("ix_torob_outbox_due", table_name="torob_outbox")
    op.drop_table("torob_outbox")
