"""Reserve the dormant catalog_manager role.

Revision ID: rbac02role01
Revises: f03dec26img1
"""

from alembic import op

revision = "rbac02role01"
down_revision = "f03dec26img1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # PostgreSQL supports adding enum labels in a transaction. No rows are
    # assigned the new label in this migration.
    op.execute("ALTER TYPE userrole ADD VALUE IF NOT EXISTS 'catalog_manager'")


def downgrade() -> None:
    # Do not silently demote/delete staff. Lock the table before the guard so
    # a concurrent writer cannot race the role check and enum cast.
    op.execute("LOCK TABLE users IN ACCESS EXCLUSIVE MODE")
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM users WHERE role::text = 'catalog_manager') THEN
                RAISE EXCEPTION 'Cannot remove catalog_manager: staff role rows remain';
            END IF;
        END;
        $;
        """
    )
    op.execute("ALTER TABLE users ALTER COLUMN role DROP DEFAULT")
    op.execute("ALTER TYPE userrole RENAME TO userrole_rbac02_old")
    op.execute("CREATE TYPE userrole AS ENUM ('super_admin', 'b2b_customer', 'b2c_customer')")
    op.execute("ALTER TABLE users ALTER COLUMN role TYPE userrole USING role::text::userrole")
    op.execute("ALTER TABLE users ALTER COLUMN role SET DEFAULT 'b2c_customer'::userrole")
    # No CASCADE: unexpected additional dependencies must fail safely.
    op.execute("DROP TYPE userrole_rbac02_old")
