"""Persist invoice tax mode and sale settlement method.

Revision ID: 0006_tax_and_settlement
Revises: 0005_quotes
"""

from alembic import op

revision = "0006_tax_and_settlement"
down_revision = "0005_quotes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE commerce.business_documents "
        "ADD COLUMN tax_mode text NOT NULL DEFAULT 'assujetti'"
    )
    op.execute(
        "ALTER TABLE commerce.business_documents ADD COLUMN settlement_method text"
    )
    op.execute(
        "ALTER TABLE commerce.business_documents ADD CONSTRAINT document_tax_mode "
        "CHECK (tax_mode IN ('assujetti', 'non_assujetti'))"
    )
    op.execute(
        "ALTER TABLE commerce.business_documents ADD CONSTRAINT document_settlement_method "
        "CHECK (settlement_method IS NULL OR settlement_method IN "
        "('cash', 'card', 'bank_transfer', 'cheque', 'other'))"
    )
    op.execute(
        "ALTER TABLE commerce.business_documents ADD CONSTRAINT document_sale_settlement_only "
        "CHECK (settlement_method IS NULL OR document_type = 'sale')"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE commerce.business_documents "
        "DROP CONSTRAINT document_sale_settlement_only"
    )
    op.execute(
        "ALTER TABLE commerce.business_documents "
        "DROP CONSTRAINT document_settlement_method"
    )
    op.execute(
        "ALTER TABLE commerce.business_documents DROP CONSTRAINT document_tax_mode"
    )
    op.execute(
        "ALTER TABLE commerce.business_documents DROP COLUMN settlement_method"
    )
    op.execute("ALTER TABLE commerce.business_documents DROP COLUMN tax_mode")
