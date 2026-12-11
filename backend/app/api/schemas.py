from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=1024)


class AdminPasswordReset(BaseModel):
    new_password: str = Field(min_length=11, max_length=1024)
    confirm_password: str = Field(min_length=11, max_length=1024)

    @model_validator(mode="after")
    def passwords_match(self):
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match.")
        return self


class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=11, max_length=1024)
    shop_id: UUID

    @field_validator("username", "full_name")
    @classmethod
    def reject_blank_user_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field must not be blank.")
        return normalized


class UserSummary(BaseModel):
    id: UUID
    username: str
    full_name: str
    organization_id: UUID
    is_admin: bool = False


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserSummary
    shops: list[UUID]


class ProductCreate(BaseModel):
    internal_reference: str = Field(min_length=1, max_length=120)
    designation: str = Field(min_length=1, max_length=300)
    unit_id: UUID
    brand_id: UUID | None = None
    category_id: UUID | None = None
    description: str | None = None
    minimum_stock: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=3)
    purchase_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=3)
    sale_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=3)
    sale_price_ttc: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=3)
    sale_tax_rate: Decimal | None = Field(
        default=None, ge=0, le=100, max_digits=5, decimal_places=2
    )
    notes: str | None = None

    @field_validator("internal_reference", "designation")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field must not be blank.")
        return normalized


class ProductUpdate(BaseModel):
    designation: str | None = Field(default=None, min_length=1, max_length=300)
    brand_id: UUID | None = None
    category_id: UUID | None = None
    description: str | None = None
    minimum_stock: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=3)
    purchase_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=3)
    sale_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=3)
    sale_price_ttc: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=3)
    sale_tax_rate: Decimal | None = Field(
        default=None, ge=0, le=100, max_digits=5, decimal_places=2
    )
    notes: str | None = None
    is_active: bool | None = None

    @field_validator("designation")
    @classmethod
    def reject_blank_designation(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Designation must not be blank.")
        return value.strip() if value is not None else None


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    internal_reference: str
    designation: str
    brand_id: UUID | None
    brand_name: str | None = None
    category_id: UUID | None
    unit_id: UUID
    unit_code: str | None = None
    description: str | None
    minimum_stock: Decimal | None
    purchase_price: Decimal | None
    sale_price: Decimal | None
    sale_price_ttc: Decimal | None
    sale_tax_rate: Decimal | None
    notes: str | None
    is_active: bool
    stock_quantity: Decimal = Decimal("0")
    vehicle_summaries: list[str] = Field(default_factory=list)
    created_at: datetime


class ProductList(BaseModel):
    items: list[ProductRead]
    total: int
    limit: int
    offset: int


class LocationCreate(BaseModel):
    shop_id: UUID
    location_code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=200)
    location_type: Literal["area", "shelf", "bin", "other"] = "shelf"
    parent_location_id: UUID | None = None
    description: str | None = None

    @field_validator("location_code", "name")
    @classmethod
    def reject_blank_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field must not be blank.")
        return normalized


class UnitRead(BaseModel):
    id: UUID
    code: str
    name: str
    decimal_places: int


class LocationRead(BaseModel):
    id: UUID
    shop_id: UUID
    parent_location_id: UUID | None
    location_code: str
    name: str
    location_type: str
    description: str | None
    is_active: bool


class InventoryMovementCreate(BaseModel):
    shop_id: UUID
    transaction_type: Literal["initial_stock", "receipt", "issue", "adjustment", "transfer"]
    product_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    source_location_id: UUID | None = None
    destination_location_id: UUID | None = None
    reference_number: str | None = Field(default=None, max_length=120)
    reason: str | None = Field(default=None, max_length=1000)
    transaction_date: datetime | None = None

    @field_validator("reference_number", "reason")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("transaction_date")
    @classmethod
    def require_timezone_aware_datetime(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("transaction_date must include a timezone.")
        return value.astimezone(UTC) if value is not None else None

    @model_validator(mode="after")
    def validate_line_endpoints(self):
        if self.transaction_type in ("initial_stock", "receipt"):
            valid = self.source_location_id is None and self.destination_location_id is not None
        elif self.transaction_type == "issue":
            valid = self.source_location_id is not None and self.destination_location_id is None
        elif self.transaction_type == "transfer":
            valid = (
                self.source_location_id is not None
                and self.destination_location_id is not None
                and self.source_location_id != self.destination_location_id
            )
        else:
            valid = (self.source_location_id is None) != (self.destination_location_id is None)
            valid = valid and bool(self.reason and self.reason.strip())
        if not valid:
            raise ValueError("Locations must match the selected inventory transaction type.")
        return self


class InventoryMovementRead(BaseModel):
    transaction_id: UUID
    transaction_type: str
    status: str
    product_id: UUID
    product_reference: str
    product_designation: str
    quantity: Decimal
    source_location_id: UUID | None
    source_location_code: str | None
    destination_location_id: UUID | None
    destination_location_code: str | None
    reference_number: str | None
    reason: str | None
    transaction_date: datetime
    posted_at: datetime


class StockBalanceRead(BaseModel):
    product_id: UUID
    product_reference: str
    product_designation: str
    location_id: UUID
    location_code: str
    location_name: str
    quantity: Decimal
    minimum_stock: Decimal | None


class InventoryTransactionRead(BaseModel):
    id: UUID
    transaction_type: str
    status: str
    transaction_date: datetime
    posted_at: datetime
    line: InventoryMovementRead


class NamedCatalogEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    is_active: bool


class CatalogEntryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Name must not be blank.")
        return normalized


class CategoryCreate(CatalogEntryCreate):
    parent_category_id: UUID | None = None


class ProductIdentifierCreate(BaseModel):
    product_id: UUID
    identifier_type: Literal["manufacturer", "oem", "aftermarket", "barcode", "supplier"]
    identifier_value: str = Field(min_length=1, max_length=160)
    source_brand_id: UUID | None = None
    is_primary: bool = False

    @field_validator("identifier_value")
    @classmethod
    def normalize_identifier(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Identifier must not be blank.")
        return normalized


class ProductIdentifierRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_id: UUID
    identifier_type: str
    identifier_value: str
    source_brand_id: UUID | None
    is_primary: bool


class VehicleCreate(BaseModel):
    make: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=120)
    generation: str | None = Field(default=None, max_length=100)
    model_code: str | None = Field(default=None, max_length=100)
    body_code: str | None = Field(default=None, max_length=100)
    trim: str | None = Field(default=None, max_length=120)
    engine_code: str | None = Field(default=None, max_length=120)
    engine_description: str | None = Field(default=None, max_length=200)
    engine_displacement_cc: Decimal | None = Field(
        default=None, gt=0, max_digits=8, decimal_places=1
    )
    fuel_type: str | None = Field(default=None, max_length=50)
    power_kw: Decimal | None = Field(default=None, gt=0, max_digits=8, decimal_places=2)
    production_start_year: int | None = Field(default=None, ge=1886, le=2200)
    production_end_year: int | None = Field(default=None, ge=1886, le=2200)
    notes: str | None = None

    @field_validator("make", "model")
    @classmethod
    def normalize_required_vehicle_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field must not be blank.")
        return normalized

    @field_validator(
        "generation",
        "model_code",
        "body_code",
        "trim",
        "engine_code",
        "engine_description",
        "fuel_type",
        "notes",
    )
    @classmethod
    def normalize_optional_vehicle_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_production_years(self):
        if (
            self.production_start_year is not None
            and self.production_end_year is not None
            and self.production_end_year < self.production_start_year
        ):
            raise ValueError("production_end_year must not precede production_start_year.")
        return self


class VehicleUpdate(BaseModel):
    make: str | None = Field(default=None, min_length=1, max_length=100)
    model: str | None = Field(default=None, min_length=1, max_length=120)
    generation: str | None = Field(default=None, max_length=100)
    model_code: str | None = Field(default=None, max_length=100)
    body_code: str | None = Field(default=None, max_length=100)
    trim: str | None = Field(default=None, max_length=120)
    engine_code: str | None = Field(default=None, max_length=120)
    engine_description: str | None = Field(default=None, max_length=200)
    engine_displacement_cc: Decimal | None = Field(
        default=None, gt=0, max_digits=8, decimal_places=1
    )
    fuel_type: str | None = Field(default=None, max_length=50)
    power_kw: Decimal | None = Field(default=None, gt=0, max_digits=8, decimal_places=2)
    production_start_year: int | None = Field(default=None, ge=1886, le=2200)
    production_end_year: int | None = Field(default=None, ge=1886, le=2200)
    notes: str | None = None
    is_active: bool | None = None

    @field_validator("make", "model")
    @classmethod
    def require_update_vehicle_identity_text(cls, value: str | None) -> str:
        if value is None or not value.strip():
            raise ValueError("This field must not be blank.")
        return value.strip()

    @field_validator(
        "generation",
        "model_code",
        "body_code",
        "trim",
        "engine_code",
        "engine_description",
        "fuel_type",
        "notes",
    )
    @classmethod
    def normalize_vehicle_update_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def reject_null_identity_and_invalid_year_order(self):
        if ("make" in self.model_fields_set and self.make is None) or (
            "model" in self.model_fields_set and self.model is None
        ):
            raise ValueError("Vehicle make and model cannot be cleared.")
        if (
            self.production_start_year is not None
            and self.production_end_year is not None
            and self.production_end_year < self.production_start_year
        ):
            raise ValueError("production_end_year must not precede production_start_year.")
        return self


class VehicleRead(BaseModel):
    id: UUID
    make: str
    model: str
    generation: str | None
    model_code: str | None
    body_code: str | None
    trim: str | None
    engine_code: str | None
    engine_description: str | None
    engine_displacement_cc: Decimal | None
    fuel_type: str | None
    power_kw: Decimal | None
    production_start_year: int | None
    production_end_year: int | None
    notes: str | None
    is_active: bool
    summary: str


class ProductFitmentCreate(BaseModel):
    vehicle_id: UUID | None = None
    vehicle: VehicleCreate | None = None
    start_year: int | None = Field(default=None, ge=1886, le=2200)
    end_year: int | None = Field(default=None, ge=1886, le=2200)
    source_name: str | None = Field(default=None, max_length=160)
    source_application: str | None = Field(default=None, max_length=1000)
    notes: str | None = None

    @field_validator("source_name", "source_application", "notes")
    @classmethod
    def normalize_fitment_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @model_validator(mode="after")
    def validate_fitment_vehicle_and_years(self):
        if (self.vehicle_id is None) == (self.vehicle is None):
            raise ValueError("Provide either vehicle_id or a new vehicle, but not both.")
        if (
            self.start_year is not None
            and self.end_year is not None
            and self.end_year < self.start_year
        ):
            raise ValueError("end_year must not precede start_year.")
        return self


class ProductFitmentUpdate(BaseModel):
    start_year: int | None = Field(default=None, ge=1886, le=2200)
    end_year: int | None = Field(default=None, ge=1886, le=2200)
    source_name: str | None = Field(default=None, max_length=160)
    source_application: str | None = Field(default=None, max_length=1000)
    notes: str | None = None
    is_active: bool | None = None

    @field_validator("source_name", "source_application", "notes")
    @classmethod
    def normalize_fitment_update_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class ProductFitmentRead(BaseModel):
    id: UUID
    product_id: UUID
    vehicle: VehicleRead
    start_year: int | None
    end_year: int | None
    source_name: str | None
    source_application: str | None
    notes: str | None
    is_active: bool


class PriceCalculationRequest(BaseModel):
    purchase_price: Decimal = Field(ge=0, max_digits=18, decimal_places=3)
    target_margin_percent: Decimal = Field(ge=0, lt=100, max_digits=7, decimal_places=4)
    tax_rate: Decimal = Field(default=Decimal("0"), ge=0, le=100, max_digits=7, decimal_places=4)


class PriceCalculationRead(BaseModel):
    purchase_price: Decimal
    target_margin_percent: Decimal
    tax_rate: Decimal
    sale_price_excluding_tax: Decimal
    tax_amount: Decimal
    sale_price_including_tax: Decimal


class ThirdPartyCreate(BaseModel):
    party_type: Literal["customer", "supplier", "both"]
    display_name: str = Field(min_length=1, max_length=200)
    legal_name: str | None = Field(default=None, max_length=240)
    tax_identifier: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=80)
    email: str | None = Field(default=None, max_length=240)
    address: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Display name must not be blank.")
        return normalized


class ThirdPartyUpdate(BaseModel):
    party_type: Literal["customer", "supplier", "both"] | None = None
    display_name: str | None = Field(default=None, min_length=1, max_length=200)
    legal_name: str | None = Field(default=None, max_length=240)
    tax_identifier: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=80)
    email: str | None = Field(default=None, max_length=240)
    address: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None

    @field_validator("display_name")
    @classmethod
    def normalize_update_name(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Display name must not be blank.")
        return value.strip() if value is not None else None


class ThirdPartyRead(ThirdPartyCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    is_active: bool


class DocumentLineCreate(BaseModel):
    product_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=3)
    tax_rate: Decimal = Field(default=Decimal("0"), ge=0, le=100, max_digits=7, decimal_places=4)
    source_location_id: UUID | None = None
    destination_location_id: UUID | None = None


class BusinessDocumentCreate(BaseModel):
    shop_id: UUID
    document_type: Literal["sale", "purchase", "quote"]
    tax_mode: Literal["assujetti", "non_assujetti"] = "assujetti"
    settlement_method: Literal["cash", "card", "bank_transfer", "cheque", "other"] | None = None
    third_party_id: UUID | None = None
    currency: str = Field(default="TND", min_length=3, max_length=3)
    tax_regime: str | None = Field(default=None, max_length=80)
    reference_number: str | None = Field(default=None, max_length=120)
    document_date: datetime | None = None
    discount_percent: Decimal = Field(
        default=Decimal("0"), ge=0, le=100, max_digits=7, decimal_places=4
    )
    stamp_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=3)
    lines: list[DocumentLineCreate] = Field(min_length=1, max_length=200)

    @field_validator("document_date")
    @classmethod
    def require_document_date_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("document_date must include a timezone.")
        return value.astimezone(UTC) if value is not None else None

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.strip().upper()


class DocumentLineRead(BaseModel):
    id: UUID
    line_number: int
    product_id: UUID
    product_reference: str
    product_designation: str
    quantity: Decimal
    unit_price: Decimal
    tax_rate: Decimal
    source_location_id: UUID | None
    destination_location_id: UUID | None
    net_amount: Decimal
    discount_amount: Decimal
    taxable_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal


class BusinessDocumentRead(BaseModel):
    id: UUID
    shop_id: UUID
    document_type: str
    status: str
    document_number: str | None
    third_party_id: UUID | None
    currency: str
    tax_regime: str | None
    tax_mode: str
    settlement_method: str | None
    reference_number: str | None
    document_date: datetime
    subtotal: Decimal
    discount_percent: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    stamp_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    outstanding_amount: Decimal
    payment_status: Literal["unpaid", "partially_paid", "paid"]
    lines: list[DocumentLineRead]


class PaymentCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=3)
    payment_method: Literal["cash", "card", "bank_transfer", "cheque", "other"]
    reference_number: str | None = Field(default=None, max_length=120)
    payment_date: datetime | None = None

    @field_validator("payment_date")
    @classmethod
    def require_payment_date_timezone(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("payment_date must include a timezone.")
        return value.astimezone(UTC) if value is not None else None


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    amount: Decimal
    payment_method: str
    reference_number: str | None
    payment_date: datetime
    status: str
    reversal_reason: str | None


class PaymentReverse(BaseModel):
    reason: str = Field(min_length=3, max_length=500)

    @field_validator("reason")
    @classmethod
    def normalize_reversal_reason(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 3:
            raise ValueError("A clear reversal reason is required.")
        return normalized


class StocktakeCreate(BaseModel):
    shop_id: UUID
    notes: str | None = Field(default=None, max_length=1000)


class StocktakeCount(BaseModel):
    counted_quantity: Decimal = Field(ge=0, max_digits=18, decimal_places=3)
    notes: str | None = Field(default=None, max_length=1000)


class ImportPreviewRow(BaseModel):
    row_number: int
    internal_reference: str
    designation: str
    unit_code: str
    brand: str | None
    category: str | None
    minimum_stock: Decimal | None
    purchase_price: Decimal | None
    sale_price: Decimal | None
    notes: str | None
    errors: list[str]


class ImportPreviewRead(BaseModel):
    filename: str
    row_count: int
    valid_count: int
    error_count: int
    rows: list[ImportPreviewRow]


class ImportJobRead(BaseModel):
    id: UUID
    source_filename: str
    import_type: str
    status: str
    row_count: int
    imported_count: int
    error_count: int
    created_at: datetime


class StocktakeItemRead(BaseModel):
    id: UUID
    product_id: UUID
    product_reference: str
    product_designation: str
    location_id: UUID
    location_code: str
    expected_quantity: Decimal
    counted_quantity: Decimal | None
    discrepancy: Decimal | None
    notes: str | None


class StocktakeRead(BaseModel):
    id: UUID
    shop_id: UUID
    status: str
    started_at: datetime
    completed_at: datetime | None
    notes: str | None
    items: list[StocktakeItemRead]


class StockAlertRead(BaseModel):
    product_id: UUID
    internal_reference: str
    designation: str
    minimum_stock: Decimal
    stock_quantity: Decimal
    shortage_quantity: Decimal


class ValuationLineRead(BaseModel):
    product_id: UUID
    internal_reference: str
    designation: str
    quantity: Decimal
    purchase_price: Decimal | None
    estimated_value: Decimal | None


class InventoryValuationRead(BaseModel):
    valuation_basis: str
    currency: str
    total_valued: Decimal
    unpriced_quantity: Decimal
    items: list[ValuationLineRead]


class MonthlySummaryRead(BaseModel):
    year: int
    month: int
    currency: str
    sales_document_count: int
    sales_subtotal: Decimal
    sales_discount: Decimal
    sales_tax: Decimal
    sales_stamp: Decimal
    sales_total: Decimal
    purchase_document_count: int
    purchase_subtotal: Decimal
    purchase_tax: Decimal
    purchase_total: Decimal
    payments_received: Decimal
    payments_made: Decimal
    is_official_tax_declaration: bool = False


class AuditLogRead(BaseModel):
    id: UUID
    user_id: UUID | None
    action: str
    entity_type: str
    entity_id: UUID | None
    occurred_at: datetime
    details: dict
