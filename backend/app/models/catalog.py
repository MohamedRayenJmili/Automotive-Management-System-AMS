from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, utc_now


class Brand(Base):
    __tablename__ = "brands"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_brands_org_id"),
        {"schema": "catalog"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now, onupdate=utc_now)


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_categories_org_id"),
        {"schema": "catalog"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    parent_category_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now, onupdate=utc_now)


class Unit(Base):
    __tablename__ = "units"
    __table_args__ = {"schema": "catalog"}

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    code: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    decimal_places: Mapped[int] = mapped_column(nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_products_org_id"),
        CheckConstraint(
            "(purchase_price IS NULL OR purchase_price >= 0) AND "
            "(sale_price IS NULL OR sale_price >= 0)",
            name="ck_products_nonnegative_prices",
        ),
        {"schema": "catalog"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    internal_reference: Mapped[str] = mapped_column(String, nullable=False)
    designation: Mapped[str] = mapped_column(String, nullable=False)
    brand_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    category_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    unit_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    description: Mapped[str | None] = mapped_column(String)
    minimum_stock: Mapped[float | None] = mapped_column(Numeric(18, 3))
    purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    sale_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    notes: Mapped[str | None] = mapped_column(String)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now, onupdate=utc_now)


class ProductIdentifier(Base):
    __tablename__ = "product_identifiers"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_product_identifiers_org_id"),
        CheckConstraint(
            "identifier_type IN ('manufacturer', 'oem', 'aftermarket', 'barcode', 'supplier')",
            name="product_identifier_type",
        ),
        CheckConstraint("trim(identifier_value) <> ''", name="product_identifier_nonblank"),
        {"schema": "catalog"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    identifier_type: Mapped[str] = mapped_column(String, nullable=False)
    identifier_value: Mapped[str] = mapped_column(String, nullable=False)
    source_brand_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)


class CatalogImportJob(Base):
    __tablename__ = "catalog_import_jobs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "shop_id"],
            ["core.shops.organization_id", "core.shops.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "created_by"],
            ["core.users.organization_id", "core.users.id"],
            ondelete="RESTRICT",
        ),
        {"schema": "catalog"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    shop_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    source_filename: Mapped[str] = mapped_column(String, nullable=False)
    import_type: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False)
    row_count: Mapped[int] = mapped_column(nullable=False)
    imported_count: Mapped[int] = mapped_column(nullable=False)
    error_count: Mapped[int] = mapped_column(nullable=False, default=0)
    created_by: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)


Index(
    "uq_brands_org_name",
    Brand.organization_id,
    func.lower(Brand.name),
    unique=True,
)
Index(
    "uq_categories_org_root_name",
    Category.organization_id,
    func.lower(func.trim(Category.name)),
    unique=True,
    postgresql_where=Category.parent_category_id.is_(None),
    sqlite_where=Category.parent_category_id.is_(None),
)
Index(
    "uq_categories_org_parent_name",
    Category.organization_id,
    Category.parent_category_id,
    func.lower(func.trim(Category.name)),
    unique=True,
    postgresql_where=Category.parent_category_id.is_not(None),
    sqlite_where=Category.parent_category_id.is_not(None),
)
Index(
    "uq_product_identifier_no_source",
    ProductIdentifier.organization_id,
    ProductIdentifier.identifier_type,
    func.lower(func.trim(ProductIdentifier.identifier_value)),
    unique=True,
    postgresql_where=ProductIdentifier.source_brand_id.is_(None),
    sqlite_where=ProductIdentifier.source_brand_id.is_(None),
)
Index(
    "uq_product_identifier_with_source",
    ProductIdentifier.organization_id,
    ProductIdentifier.identifier_type,
    ProductIdentifier.source_brand_id,
    func.lower(func.trim(ProductIdentifier.identifier_value)),
    unique=True,
    postgresql_where=ProductIdentifier.source_brand_id.is_not(None),
    sqlite_where=ProductIdentifier.source_brand_id.is_not(None),
)
Index(
    "uq_product_primary_identifier",
    ProductIdentifier.organization_id,
    ProductIdentifier.product_id,
    ProductIdentifier.identifier_type,
    unique=True,
    postgresql_where=ProductIdentifier.is_primary.is_(True),
    sqlite_where=ProductIdentifier.is_primary.is_(True),
)
