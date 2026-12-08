from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Boolean, CheckConstraint, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utc_now


class StorageLocation(Base):
    __tablename__ = "storage_locations"
    __table_args__ = (
        UniqueConstraint("organization_id", "shop_id", "id", name="uq_locations_shop_id"),
        {"schema": "inventory"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    shop_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    parent_location_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    location_code: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    location_type: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(String)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now, onupdate=utc_now)


class StockBalance(Base):
    __tablename__ = "stock_balances"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="nonnegative_quantity"),
        {"schema": "inventory"},
    )

    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    shop_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    product_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    storage_location_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False, default=Decimal("0"))
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now, onupdate=utc_now)


class InventoryTransaction(Base):
    __tablename__ = "inventory_transactions"
    __table_args__ = (
        UniqueConstraint("organization_id", "shop_id", "id", name="uq_transactions_shop_id"),
        {"schema": "inventory"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    shop_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    reference_number: Mapped[str | None] = mapped_column(String)
    reason: Mapped[str | None] = mapped_column(String)
    created_by: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    posted_by: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    transaction_date: Mapped[datetime] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    posted_at: Mapped[datetime | None] = mapped_column()
    reversal_of_transaction_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))


class InventoryTransactionLine(Base):
    __tablename__ = "inventory_transaction_lines"
    __table_args__ = (
        UniqueConstraint("transaction_id", "line_number", name="uq_transaction_line_number"),
        {"schema": "inventory"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    shop_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    transaction_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(nullable=False)
    product_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    source_location_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    destination_location_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    unit_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    notes: Mapped[str | None] = mapped_column(String)


class StocktakingSession(Base):
    __tablename__ = "stocktaking_sessions"
    __table_args__ = (
        UniqueConstraint("organization_id", "shop_id", "id", name="uq_stocktake_shop_id"),
        {"schema": "inventory"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    shop_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    started_by: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    completed_by: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    started_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column()
    notes: Mapped[str | None] = mapped_column(String)
    adjustment_transaction_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))


class StocktakingItem(Base):
    __tablename__ = "stocktaking_items"
    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "product_id",
            "storage_location_id",
            name="uq_stocktake_item",
        ),
        {"schema": "inventory"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    shop_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    session_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    storage_location_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    expected_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    counted_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    discrepancy: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    notes: Mapped[str | None] = mapped_column(String)
