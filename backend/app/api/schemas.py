from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=1024)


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
    notes: str | None
    is_active: bool
    stock_quantity: Decimal = Decimal("0")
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
