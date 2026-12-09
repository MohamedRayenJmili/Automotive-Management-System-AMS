"""Support non-stock quote documents.

Revision ID: 0005_quotes
Revises: 0004_product_price_constraints
"""

from alembic import op

revision = "0005_quotes"
down_revision = "0004_product_price_constraints"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE commerce.business_documents "
        "DROP CONSTRAINT business_documents_document_type_check"
    )
    op.execute(
        "ALTER TABLE commerce.business_documents "
        "ADD CONSTRAINT business_documents_document_type_check "
        "CHECK (document_type IN ('sale', 'purchase', 'quote'))"
    )
    op.execute(
        "ALTER TABLE commerce.document_sequences "
        "DROP CONSTRAINT document_sequences_document_type_check"
    )
    op.execute(
        "ALTER TABLE commerce.document_sequences "
        "ADD CONSTRAINT document_sequences_document_type_check "
        "CHECK (document_type IN ('sale', 'purchase', 'quote'))"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE commerce.business_documents "
        "DROP CONSTRAINT business_documents_document_type_check"
    )
    op.execute(
        "ALTER TABLE commerce.business_documents "
        "ADD CONSTRAINT business_documents_document_type_check "
        "CHECK (document_type IN ('sale', 'purchase'))"
    )
    op.execute(
        "ALTER TABLE commerce.document_sequences "
        "DROP CONSTRAINT document_sequences_document_type_check"
    )
    op.execute(
        "ALTER TABLE commerce.document_sequences "
        "ADD CONSTRAINT document_sequences_document_type_check "
        "CHECK (document_type IN ('sale', 'purchase'))"
    )
