"""Add product image role without changing legacy image meaning."""

from alembic import op
import sqlalchemy as sa

revision = "f03dec26img1"
down_revision = 'j0k1l2m3n4o5'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("product_images", sa.Column("image_role", sa.String(length=32),
                  nullable=False, server_default="legacy_unknown"))
    op.create_check_constraint("ck_product_images_image_role", "product_images",
                               "image_role IN ('legacy_unknown', 'exact_model', 'family_representative')")


def downgrade():
    conn = op.get_bind()
    count = conn.execute(sa.text("SELECT count(*) FROM product_images WHERE image_role <> 'legacy_unknown'")).scalar_one()
    if count:
        raise RuntimeError("Refuse downgrade: reviewed image-role metadata exists")
    op.drop_constraint("ck_product_images_image_role", "product_images", type_="check")
    op.drop_column("product_images", "image_role")
