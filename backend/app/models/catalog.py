from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
    and_,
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
            "(sale_price IS NULL OR sale_price >= 0) AND "
            "(sale_price_ttc IS NULL OR sale_price_ttc >= 0)",
            name="ck_products_nonnegative_prices",
        ),
        CheckConstraint(
            "sale_tax_rate IS NULL OR sale_tax_rate BETWEEN 0 AND 100",
            name="ck_products_sale_tax_rate",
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
    sale_price_ttc: Mapped[Decimal | None] = mapped_column(Numeric(18, 3))
    sale_tax_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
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


class Vehicle(Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_vehicles_org_id"),
        ForeignKeyConstraint(
            ["organization_id"],
            ["core.organizations.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("trim(make) <> ''", name="vehicle_make_nonblank"),
        CheckConstraint("trim(model) <> ''", name="vehicle_model_nonblank"),
        CheckConstraint(
            "engine_displacement_cc IS NULL OR engine_displacement_cc > 0",
            name="vehicle_positive_displacement",
        ),
        CheckConstraint("power_kw IS NULL OR power_kw > 0", name="vehicle_positive_power"),
        CheckConstraint(
            "production_start_year IS NULL OR production_start_year BETWEEN 1886 AND 2200",
            name="vehicle_production_start_year_range",
        ),
        CheckConstraint(
            "production_end_year IS NULL OR production_end_year BETWEEN 1886 AND 2200",
            name="vehicle_production_end_year_range",
        ),
        CheckConstraint(
            "production_end_year IS NULL OR production_start_year IS NULL "
            "OR production_end_year >= production_start_year",
            name="vehicle_production_year_range",
        ),
        {"schema": "catalog"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    make: Mapped[str] = mapped_column(String(100), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    generation: Mapped[str | None] = mapped_column(String(100))
    model_code: Mapped[str | None] = mapped_column(String(100))
    body_code: Mapped[str | None] = mapped_column(String(100))
    trim: Mapped[str | None] = mapped_column(String(120))
    engine_code: Mapped[str | None] = mapped_column(String(120))
    engine_description: Mapped[str | None] = mapped_column(String(200))
    engine_displacement_cc: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    fuel_type: Mapped[str | None] = mapped_column(String(50))
    power_kw: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    production_start_year: Mapped[int | None] = mapped_column(SmallInteger)
    production_end_year: Mapped[int | None] = mapped_column(SmallInteger)
    notes: Mapped[str | None] = mapped_column(String)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now, onupdate=utc_now)


class ProductVehicleFitment(Base):
    __tablename__ = "product_vehicle_fitments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["catalog.products.organization_id", "catalog.products.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "vehicle_id"],
            ["catalog.vehicles.organization_id", "catalog.vehicles.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "organization_id", "product_id", "vehicle_id", name="uq_fitment_product_vehicle"
        ),
        CheckConstraint(
            "end_year IS NULL OR start_year IS NULL OR end_year >= start_year",
            name="fitment_year_range",
        ),
        CheckConstraint(
            "start_year IS NULL OR start_year BETWEEN 1886 AND 2200",
            name="fitment_start_year_bounds",
        ),
        CheckConstraint(
            "end_year IS NULL OR end_year BETWEEN 1886 AND 2200",
            name="fitment_end_year_bounds",
        ),
        {"schema": "catalog"},
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    product_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    vehicle_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    start_year: Mapped[int | None] = mapped_column(SmallInteger)
    end_year: Mapped[int | None] = mapped_column(SmallInteger)
    source_name: Mapped[str | None] = mapped_column(String(160))
    source_application: Mapped[str | None] = mapped_column(String(1000))
    notes: Mapped[str | None] = mapped_column(String)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(nullable=False, default=utc_now, onupdate=utc_now)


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
    postgresql_where=and_(
        ProductIdentifier.source_brand_id.is_(None), ProductIdentifier.identifier_type != "oem"
    ),
    sqlite_where=and_(
        ProductIdentifier.source_brand_id.is_(None), ProductIdentifier.identifier_type != "oem"
    ),
)
Index(
    "uq_product_identifier_with_source",
    ProductIdentifier.organization_id,
    ProductIdentifier.identifier_type,
    ProductIdentifier.source_brand_id,
    func.lower(func.trim(ProductIdentifier.identifier_value)),
    unique=True,
    postgresql_where=and_(
        ProductIdentifier.source_brand_id.is_not(None), ProductIdentifier.identifier_type != "oem"
    ),
    sqlite_where=and_(
        ProductIdentifier.source_brand_id.is_not(None), ProductIdentifier.identifier_type != "oem"
    ),
)
Index(
    "uq_oem_product_identifier_no_source",
    ProductIdentifier.organization_id,
    ProductIdentifier.product_id,
    func.lower(func.trim(ProductIdentifier.identifier_value)),
    unique=True,
    postgresql_where=and_(
        ProductIdentifier.identifier_type == "oem", ProductIdentifier.source_brand_id.is_(None)
    ),
    sqlite_where=and_(
        ProductIdentifier.identifier_type == "oem", ProductIdentifier.source_brand_id.is_(None)
    ),
)
Index(
    "uq_oem_product_identifier_with_source",
    ProductIdentifier.organization_id,
    ProductIdentifier.product_id,
    ProductIdentifier.source_brand_id,
    func.lower(func.trim(ProductIdentifier.identifier_value)),
    unique=True,
    postgresql_where=and_(
        ProductIdentifier.identifier_type == "oem",
        ProductIdentifier.source_brand_id.is_not(None),
    ),
    sqlite_where=and_(
        ProductIdentifier.identifier_type == "oem",
        ProductIdentifier.source_brand_id.is_not(None),
    ),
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
Index(
    "uq_vehicles_org_identity",
    Vehicle.organization_id,
    func.lower(func.trim(Vehicle.make)),
    func.lower(func.trim(Vehicle.model)),
    func.lower(func.trim(func.coalesce(Vehicle.generation, ""))),
    func.lower(func.trim(func.coalesce(Vehicle.model_code, ""))),
    func.lower(func.trim(func.coalesce(Vehicle.body_code, ""))),
    func.lower(func.trim(func.coalesce(Vehicle.trim, ""))),
    func.lower(func.trim(func.coalesce(Vehicle.engine_code, ""))),
    func.lower(func.trim(func.coalesce(Vehicle.fuel_type, ""))),
    func.coalesce(Vehicle.engine_displacement_cc, 0),
    func.coalesce(Vehicle.power_kw, 0),
    unique=True,
)
Index(
    "ix_vehicles_org_make_model",
    Vehicle.organization_id,
    func.lower(Vehicle.make),
    func.lower(Vehicle.model),
)
Index(
    "ix_fitments_org_product_active",
    ProductVehicleFitment.organization_id,
    ProductVehicleFitment.product_id,
    ProductVehicleFitment.is_active,
)
Index(
    "ix_fitments_org_vehicle_active",
    ProductVehicleFitment.organization_id,
    ProductVehicleFitment.vehicle_id,
    ProductVehicleFitment.is_active,
)
