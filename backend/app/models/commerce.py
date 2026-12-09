from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utc_now


class ThirdParty(Base):
    __tablename__ = "third_parties"
    __table_args__ = (
        CheckConstraint("party_type IN ('customer', 'supplier', 'both')", name="third_party_type"),
        UniqueConstraint("organization_id", "id", name="uq_third_parties_org_id"),
        {"schema": "commerce"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("core.organizations.id"), nullable=False
    )
    party_type: Mapped[str] = mapped_column(String, nullable=False)
    display_name: Mapped[str] = mapped_column(String, nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String)
    tax_identifier: Mapped[str | None] = mapped_column(String)
    phone: Mapped[str | None] = mapped_column(String)
    email: Mapped[str | None] = mapped_column(String)
    address: Mapped[str | None] = mapped_column(String)
    notes: Mapped[str | None] = mapped_column(String)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now, onupdate=utc_now)


class BusinessDocument(Base):
    __tablename__ = "business_documents"
    __table_args__ = (
        UniqueConstraint("organization_id", "shop_id", "id", name="uq_documents_shop_id"),
        UniqueConstraint("shop_id", "document_number", name="uq_documents_shop_number"),
        CheckConstraint("status IN ('draft', 'validated', 'cancelled')", name="document_status"),
        CheckConstraint("document_type IN ('sale', 'purchase', 'quote')", name="document_type"),
        CheckConstraint(
            "tax_mode IN ('assujetti', 'non_assujetti')", name="document_tax_mode"
        ),
        CheckConstraint(
            "settlement_method IS NULL OR settlement_method IN "
            "('cash', 'card', 'bank_transfer', 'cheque', 'other')",
            name="document_settlement_method",
        ),
        CheckConstraint(
            "settlement_method IS NULL OR document_type = 'sale'",
            name="document_sale_settlement_only",
        ),
        CheckConstraint(
            "(status = 'draft' AND document_number IS NULL AND validated_at IS NULL) OR "
            "(status <> 'draft' AND document_number IS NOT NULL AND validated_at IS NOT NULL)",
            name="document_number_state",
        ),
        CheckConstraint(
            "(status = 'cancelled' AND cancelled_at IS NOT NULL AND cancelled_by IS NOT NULL "
            "AND cancellation_reason IS NOT NULL) OR "
            "(status <> 'cancelled' AND cancelled_at IS NULL)",
            name="document_cancellation_state",
        ),
        ForeignKeyConstraint(
            ["organization_id", "shop_id"],
            ["core.shops.organization_id", "core.shops.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "third_party_id"],
            ["commerce.third_parties.organization_id", "commerce.third_parties.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "created_by"],
            ["core.users.organization_id", "core.users.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "validated_by"],
            ["core.users.organization_id", "core.users.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "cancelled_by"],
            ["core.users.organization_id", "core.users.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "shop_id", "inventory_transaction_id"],
            [
                "inventory.inventory_transactions.organization_id",
                "inventory.inventory_transactions.shop_id",
                "inventory.inventory_transactions.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "shop_id", "reversal_transaction_id"],
            [
                "inventory.inventory_transactions.organization_id",
                "inventory.inventory_transactions.shop_id",
                "inventory.inventory_transactions.id",
            ],
            ondelete="RESTRICT",
        ),
        {"schema": "commerce"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    shop_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    document_type: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="draft")
    document_number: Mapped[str | None] = mapped_column(String)
    third_party_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    currency: Mapped[str] = mapped_column(String, nullable=False, default="TND")
    tax_regime: Mapped[str | None] = mapped_column(String)
    tax_mode: Mapped[str] = mapped_column(String, nullable=False, default="assujetti")
    settlement_method: Mapped[str | None] = mapped_column(String)
    reference_number: Mapped[str | None] = mapped_column(String)
    document_date: Mapped[datetime] = mapped_column(nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False, default=0)
    discount_percent: Mapped[Decimal] = mapped_column(Numeric(7, 4), nullable=False, default=0)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False, default=0)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False, default=0)
    stamp_amount: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False, default=0)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False, default=0)
    created_by: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    validated_by: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    validated_at: Mapped[datetime | None] = mapped_column()
    cancelled_by: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    cancelled_at: Mapped[datetime | None] = mapped_column()
    cancellation_reason: Mapped[str | None] = mapped_column(String)
    inventory_transaction_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    reversal_transaction_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now, onupdate=utc_now)


class BusinessDocumentLine(Base):
    __tablename__ = "business_document_lines"
    __table_args__ = (
        UniqueConstraint("document_id", "line_number", name="uq_document_line_number"),
        CheckConstraint("quantity > 0", name="document_line_positive_quantity"),
        CheckConstraint("unit_price >= 0", name="document_line_nonnegative_price"),
        CheckConstraint("tax_rate >= 0 AND tax_rate <= 100", name="document_line_tax_rate"),
        CheckConstraint(
            "net_amount >= 0 AND discount_amount >= 0 AND taxable_amount >= 0 "
            "AND tax_amount >= 0 AND total_amount >= 0",
            name="document_line_nonnegative_totals",
        ),
        CheckConstraint(
            "(source_location_id IS NULL) != (destination_location_id IS NULL)",
            name="document_line_exactly_one_location",
        ),
        ForeignKeyConstraint(
            ["organization_id", "shop_id", "document_id"],
            [
                "commerce.business_documents.organization_id",
                "commerce.business_documents.shop_id",
                "commerce.business_documents.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["catalog.products.organization_id", "catalog.products.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "shop_id", "source_location_id"],
            [
                "inventory.storage_locations.organization_id",
                "inventory.storage_locations.shop_id",
                "inventory.storage_locations.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "shop_id", "destination_location_id"],
            [
                "inventory.storage_locations.organization_id",
                "inventory.storage_locations.shop_id",
                "inventory.storage_locations.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["unit_id"],
            ["catalog.units.id"],
            ondelete="RESTRICT",
        ),
        {"schema": "commerce"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    shop_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    document_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(nullable=False)
    product_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    product_reference: Mapped[str] = mapped_column(String, nullable=False)
    product_designation: Mapped[str] = mapped_column(String, nullable=False)
    unit_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(7, 4), nullable=False, default=0)
    source_location_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    destination_location_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    net_amount: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    taxable_amount: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)


class DocumentSequence(Base):
    __tablename__ = "document_sequences"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('sale', 'purchase', 'quote')", name="document_sequence_type"
        ),
        CheckConstraint("calendar_year BETWEEN 2000 AND 2200", name="document_sequence_year"),
        CheckConstraint("next_number > 0", name="document_sequence_next_number"),
        ForeignKeyConstraint(
            ["organization_id", "shop_id"],
            ["core.shops.organization_id", "core.shops.id"],
            ondelete="RESTRICT",
        ),
        {"schema": "commerce"},
    )

    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    shop_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    document_type: Mapped[str] = mapped_column(String, primary_key=True)
    calendar_year: Mapped[int] = mapped_column(primary_key=True)
    next_number: Mapped[int] = mapped_column(nullable=False)


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint("amount > 0", name="payment_positive_amount"),
        CheckConstraint("status IN ('posted', 'reversed')", name="payment_status"),
        CheckConstraint(
            "(status = 'posted' AND reversed_at IS NULL AND reversed_by IS NULL) OR "
            "(status = 'reversed' AND reversed_at IS NOT NULL AND reversed_by IS NOT NULL "
            "AND reversal_reason IS NOT NULL)",
            name="payment_reversal_state",
        ),
        ForeignKeyConstraint(
            ["organization_id", "shop_id", "document_id"],
            [
                "commerce.business_documents.organization_id",
                "commerce.business_documents.shop_id",
                "commerce.business_documents.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "created_by"],
            ["core.users.organization_id", "core.users.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "reversed_by"],
            ["core.users.organization_id", "core.users.id"],
            ondelete="RESTRICT",
        ),
        {"schema": "commerce"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    shop_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    document_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    payment_method: Mapped[str] = mapped_column(String, nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String)
    payment_date: Mapped[datetime] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="posted")
    created_by: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    reversed_by: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    reversed_at: Mapped[datetime | None] = mapped_column()
    reversal_reason: Mapped[str | None] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
