"""Store TTC sale price alongside HT catalog price.

Revision ID: 0008_product_ttc_price
Revises: 0007_vehicle_fitments
"""

from alembic import op

revision = "0008_product_ttc_price"
down_revision = "0007_vehicle_fitments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE catalog.products ADD COLUMN sale_price_ttc numeric(18, 3)"
    )
    op.execute(
        "ALTER TABLE catalog.products DROP CONSTRAINT ck_products_nonnegative_prices"
    )
    op.execute(
        "ALTER TABLE catalog.products ADD CONSTRAINT ck_products_nonnegative_prices "
        "CHECK ((purchase_price IS NULL OR purchase_price >= 0) AND "
        "(sale_price IS NULL OR sale_price >= 0) AND "
        "(sale_price_ttc IS NULL OR sale_price_ttc >= 0))"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE catalog.products DROP CONSTRAINT ck_products_nonnegative_prices"
    )
    op.execute("ALTER TABLE catalog.products DROP COLUMN sale_price_ttc")
    op.execute(
        "ALTER TABLE catalog.products ADD CONSTRAINT ck_products_nonnegative_prices "
        "CHECK ((purchase_price IS NULL OR purchase_price >= 0) AND "
        "(sale_price IS NULL OR sale_price >= 0))"
    )
