"""Store the TVA rate used to calculate product TTC sale prices.

Revision ID: 0009_product_sale_tax_rate
Revises: 0008_product_ttc_price
"""

from alembic import op

revision = "0009_product_sale_tax_rate"
down_revision = "0008_product_ttc_price"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE catalog.products ADD COLUMN sale_tax_rate numeric(5, 2)"
    )
    op.execute(
        "ALTER TABLE catalog.products ADD CONSTRAINT ck_products_sale_tax_rate "
        "CHECK (sale_tax_rate IS NULL OR sale_tax_rate BETWEEN 0 AND 100)"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE catalog.products DROP CONSTRAINT ck_products_sale_tax_rate"
    )
    op.execute("ALTER TABLE catalog.products DROP COLUMN sale_tax_rate")
