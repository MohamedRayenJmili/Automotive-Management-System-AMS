from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_shop_permission
from app.api.schemas import (
    CatalogEntryCreate,
    CategoryCreate,
    NamedCatalogEntry,
    PriceCalculationRead,
    PriceCalculationRequest,
    ProductIdentifierCreate,
    ProductIdentifierRead,
)
from app.core.database import get_db
from app.models import (
    AuditLog,
    Brand,
    Category,
    Product,
    ProductIdentifier,
    User,
)

catalog_router = APIRouter()
MONEY_SCALE = Decimal("0.001")


def _audit_catalog_change(
    session: Session, user: User, shop_id: UUID, action: str, entity_type: str, entity_id: UUID
) -> None:
    session.add(
        AuditLog(
            id=uuid4(),
            organization_id=user.organization_id,
            shop_id=shop_id,
            user_id=user.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details={},
        )
    )


@catalog_router.get("/brands", response_model=list[NamedCatalogEntry])
def list_brands(
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.product.read", session)
    return list(
        session.scalars(
            select(Brand)
            .where(Brand.organization_id == user.organization_id, Brand.is_active.is_(True))
            .order_by(Brand.name)
        )
    )


@catalog_router.post("/brands", response_model=NamedCatalogEntry, status_code=201)
def create_brand(
    payload: CatalogEntryCreate,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.brand.write", session)
    brand = Brand(id=uuid4(), organization_id=user.organization_id, name=payload.name)
    session.add(brand)
    _audit_catalog_change(session, user, shop_id, "catalog.brand.created", "brand", brand.id)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Brand already exists.") from None
    return brand


@catalog_router.get("/categories", response_model=list[NamedCatalogEntry])
def list_categories(
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.product.read", session)
    return list(
        session.scalars(
            select(Category)
            .where(Category.organization_id == user.organization_id, Category.is_active.is_(True))
            .order_by(Category.name)
        )
    )


@catalog_router.post("/categories", response_model=NamedCatalogEntry, status_code=201)
def create_category(
    payload: CategoryCreate,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.category.write", session)
    if (
        payload.parent_category_id is not None
        and session.scalar(
            select(Category.id).where(
                Category.id == payload.parent_category_id,
                Category.organization_id == user.organization_id,
                Category.is_active.is_(True),
            )
        )
        is None
    ):
        raise HTTPException(status_code=422, detail="Parent category is not active.")
    category = Category(
        id=uuid4(),
        organization_id=user.organization_id,
        parent_category_id=payload.parent_category_id,
        name=payload.name,
    )
    session.add(category)
    _audit_catalog_change(
        session, user, shop_id, "catalog.category.created", "category", category.id
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="Category conflicts with existing data."
        ) from None
    return category


@catalog_router.get(
    "/products/{product_id}/identifiers", response_model=list[ProductIdentifierRead]
)
def list_product_identifiers(
    product_id: UUID,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.product.read", session)
    product = session.scalar(
        select(Product.id).where(
            Product.id == product_id, Product.organization_id == user.organization_id
        )
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    return list(
        session.scalars(
            select(ProductIdentifier)
            .where(
                ProductIdentifier.organization_id == user.organization_id,
                ProductIdentifier.product_id == product_id,
            )
            .order_by(ProductIdentifier.identifier_type, ProductIdentifier.identifier_value)
        )
    )


@catalog_router.post(
    "/products/{product_id}/identifiers",
    response_model=ProductIdentifierRead,
    status_code=201,
)
def create_product_identifier(
    product_id: UUID,
    payload: ProductIdentifierCreate,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.identifier.write", session)
    if payload.product_id != product_id:
        raise HTTPException(status_code=422, detail="Product identifiers must match the path.")
    if (
        session.scalar(
            select(Product.id).where(
                Product.id == product_id,
                Product.organization_id == user.organization_id,
                Product.is_active.is_(True),
            )
        )
        is None
    ):
        raise HTTPException(status_code=404, detail="Active product not found.")
    if (
        payload.source_brand_id is not None
        and session.scalar(
            select(Brand.id).where(
                Brand.id == payload.source_brand_id,
                Brand.organization_id == user.organization_id,
                Brand.is_active.is_(True),
            )
        )
        is None
    ):
        raise HTTPException(status_code=422, detail="Identifier brand is not active.")
    identifier = ProductIdentifier(
        id=uuid4(),
        organization_id=user.organization_id,
        product_id=product_id,
        identifier_type=payload.identifier_type,
        identifier_value=payload.identifier_value,
        source_brand_id=payload.source_brand_id,
        is_primary=payload.is_primary,
    )
    session.add(identifier)
    _audit_catalog_change(
        session,
        user,
        shop_id,
        "catalog.product_identifier.created",
        "product_identifier",
        identifier.id,
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409,
            detail="Identifier is already used or this type already has a primary value.",
        ) from None
    return identifier


@catalog_router.post("/pricing/calculate", response_model=PriceCalculationRead)
def calculate_sale_price(
    payload: PriceCalculationRequest,
    _: User = Depends(get_current_user),
):
    """Calculate a sale price from a target gross margin, not markup."""
    multiplier = Decimal("1") - payload.target_margin_percent / Decimal("100")
    net_price = (payload.purchase_price / multiplier).quantize(MONEY_SCALE, rounding=ROUND_HALF_UP)
    tax_amount = (net_price * payload.tax_rate / Decimal("100")).quantize(
        MONEY_SCALE, rounding=ROUND_HALF_UP
    )
    return PriceCalculationRead(
        purchase_price=payload.purchase_price,
        target_margin_percent=payload.target_margin_percent,
        tax_rate=payload.tax_rate,
        sale_price_excluding_tax=net_price,
        tax_amount=tax_amount,
        sale_price_including_tax=net_price + tax_amount,
    )
