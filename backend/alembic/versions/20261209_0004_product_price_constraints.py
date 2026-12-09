"""Enforce non-negative catalog prices in PostgreSQL.

Revision ID: 0004_product_price_constraints
Revises: 0003_phase4_staff_permissions
"""

from alembic import op

revision = "0004_product_price_constraints"
down_revision = "0003_phase4_staff_permissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE catalog.products
    ADD CONSTRAINT ck_products_nonnegative_prices
    CHECK (
        (purchase_price IS NULL OR purchase_price >= 0)
        AND (sale_price IS NULL OR sale_price >= 0)
    )
    """)


def downgrade() -> None:
    op.execute(
        "ALTER TABLE catalog.products DROP CONSTRAINT ck_products_nonnegative_prices"
    )
