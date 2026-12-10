from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_shop_permission
from app.api.schemas import (
    CatalogEntryCreate,
    CategoryCreate,
    NamedCatalogEntry,
    PriceCalculationRead,
    PriceCalculationRequest,
    ProductFitmentCreate,
    ProductFitmentRead,
    ProductFitmentUpdate,
    ProductIdentifierCreate,
    ProductIdentifierRead,
    VehicleCreate,
    VehicleRead,
    VehicleUpdate,
)
from app.core.database import get_db
from app.models import (
    AuditLog,
    Brand,
    Category,
    Product,
    ProductIdentifier,
    ProductVehicleFitment,
    User,
    Vehicle,
)
from app.services.catalog import vehicle_summary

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


def _vehicle_read(vehicle: Vehicle) -> VehicleRead:
    return VehicleRead(
        id=vehicle.id,
        make=vehicle.make,
        model=vehicle.model,
        generation=vehicle.generation,
        model_code=vehicle.model_code,
        body_code=vehicle.body_code,
        trim=vehicle.trim,
        engine_code=vehicle.engine_code,
        engine_description=vehicle.engine_description,
        engine_displacement_cc=vehicle.engine_displacement_cc,
        fuel_type=vehicle.fuel_type,
        power_kw=vehicle.power_kw,
        production_start_year=vehicle.production_start_year,
        production_end_year=vehicle.production_end_year,
        notes=vehicle.notes,
        is_active=vehicle.is_active,
        summary=vehicle_summary(vehicle),
    )


def _fitment_read(session: Session, fitment: ProductVehicleFitment) -> ProductFitmentRead:
    vehicle = session.scalar(
        select(Vehicle).where(
            Vehicle.id == fitment.vehicle_id,
            Vehicle.organization_id == fitment.organization_id,
        )
    )
    if vehicle is None:
        raise RuntimeError("Product fitment has no vehicle in its organization.")
    return ProductFitmentRead(
        id=fitment.id,
        product_id=fitment.product_id,
        vehicle=_vehicle_read(vehicle),
        start_year=fitment.start_year,
        end_year=fitment.end_year,
        source_name=fitment.source_name,
        source_application=fitment.source_application,
        notes=fitment.notes,
        is_active=fitment.is_active,
    )


def _vehicle_identity_filters(organization_id: UUID, payload: VehicleCreate):
    optional_text_fields = (
        ("generation", payload.generation),
        ("model_code", payload.model_code),
        ("body_code", payload.body_code),
        ("trim", payload.trim),
        ("engine_code", payload.engine_code),
        ("fuel_type", payload.fuel_type),
    )
    filters = [
        Vehicle.organization_id == organization_id,
        func.lower(func.trim(Vehicle.make)) == payload.make.casefold(),
        func.lower(func.trim(Vehicle.model)) == payload.model.casefold(),
        *(
            func.lower(func.trim(func.coalesce(getattr(Vehicle, field), "")))
            == (value or "").casefold()
            for field, value in optional_text_fields
        ),
        Vehicle.engine_displacement_cc == payload.engine_displacement_cc,
        Vehicle.power_kw == payload.power_kw,
    ]
    return filters


@catalog_router.get("/vehicles", response_model=list[VehicleRead])
def list_vehicles(
    shop_id: UUID,
    search: str | None = Query(default=None, max_length=200),
    include_archived: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.product.read", session)
    filters = [Vehicle.organization_id == user.organization_id]
    if not include_archived:
        filters.append(Vehicle.is_active.is_(True))
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Vehicle.make.ilike(term),
                Vehicle.model.ilike(term),
                Vehicle.generation.ilike(term),
                Vehicle.model_code.ilike(term),
                Vehicle.body_code.ilike(term),
                Vehicle.trim.ilike(term),
                Vehicle.engine_code.ilike(term),
                Vehicle.engine_description.ilike(term),
                Vehicle.fuel_type.ilike(term),
            )
        )
    vehicles = session.scalars(
        select(Vehicle)
        .where(*filters)
        .order_by(Vehicle.make, Vehicle.model, Vehicle.generation, Vehicle.engine_code)
        .limit(limit)
        .offset(offset)
    )
    return [_vehicle_read(vehicle) for vehicle in vehicles]


@catalog_router.post("/vehicles", response_model=VehicleRead, status_code=201)
def create_vehicle(
    payload: VehicleCreate,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.product.write", session)
    if session.scalar(
        select(Vehicle.id).where(*_vehicle_identity_filters(user.organization_id, payload))
    ):
        raise HTTPException(status_code=409, detail="Vehicle specification already exists.")
    vehicle = Vehicle(
        id=uuid4(),
        organization_id=user.organization_id,
        **payload.model_dump(),
    )
    session.add(vehicle)
    _audit_catalog_change(session, user, shop_id, "catalog.vehicle.created", "vehicle", vehicle.id)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="Vehicle specification already exists."
        ) from None
    session.refresh(vehicle)
    return _vehicle_read(vehicle)


@catalog_router.patch("/vehicles/{vehicle_id}", response_model=VehicleRead)
def update_vehicle(
    vehicle_id: UUID,
    payload: VehicleUpdate,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.product.write", session)
    vehicle = session.scalar(
        select(Vehicle).where(
            Vehicle.id == vehicle_id,
            Vehicle.organization_id == user.organization_id,
        )
    )
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Vehicle not found.")
    updates = payload.model_dump(exclude_unset=True)
    candidate_start = updates.get("production_start_year", vehicle.production_start_year)
    candidate_end = updates.get("production_end_year", vehicle.production_end_year)
    if (
        candidate_start is not None
        and candidate_end is not None
        and candidate_end < candidate_start
    ):
        raise HTTPException(
            status_code=422, detail="Production end year must not precede start year."
        )
    for field, value in updates.items():
        setattr(vehicle, field, value)
    session.add(vehicle)
    _audit_catalog_change(session, user, shop_id, "catalog.vehicle.updated", "vehicle", vehicle.id)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="Vehicle conflicts with an existing specification."
        ) from None
    session.refresh(vehicle)
    return _vehicle_read(vehicle)


@catalog_router.get("/products/{product_id}/fitments", response_model=list[ProductFitmentRead])
def list_product_fitments(
    product_id: UUID,
    shop_id: UUID,
    include_archived: bool = False,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.product.read", session)
    product = session.scalar(
        select(Product.id).where(
            Product.id == product_id,
            Product.organization_id == user.organization_id,
        )
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    filters = [
        ProductVehicleFitment.organization_id == user.organization_id,
        ProductVehicleFitment.product_id == product_id,
    ]
    if not include_archived:
        filters.append(ProductVehicleFitment.is_active.is_(True))
    fitments = session.scalars(
        select(ProductVehicleFitment)
        .where(*filters)
        .order_by(ProductVehicleFitment.start_year, ProductVehicleFitment.end_year)
    )
    return [_fitment_read(session, fitment) for fitment in fitments]


@catalog_router.post(
    "/products/{product_id}/fitments",
    response_model=ProductFitmentRead,
    status_code=201,
)
def create_product_fitment(
    product_id: UUID,
    payload: ProductFitmentCreate,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.product.write", session)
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

    vehicle = None
    if payload.vehicle_id is not None:
        vehicle = session.scalar(
            select(Vehicle).where(
                Vehicle.id == payload.vehicle_id,
                Vehicle.organization_id == user.organization_id,
                Vehicle.is_active.is_(True),
            )
        )
        if vehicle is None:
            raise HTTPException(status_code=422, detail="Active vehicle not found.")
    elif payload.vehicle is not None:
        existing_vehicle = session.scalar(
            select(Vehicle).where(*_vehicle_identity_filters(user.organization_id, payload.vehicle))
        )
        if existing_vehicle is not None:
            if not existing_vehicle.is_active:
                raise HTTPException(
                    status_code=409,
                    detail="Matching vehicle is archived; reactivate it before use.",
                )
            vehicle = existing_vehicle
        else:
            vehicle = Vehicle(
                id=uuid4(),
                organization_id=user.organization_id,
                **payload.vehicle.model_dump(),
            )
            session.add(vehicle)

    existing_fitment = session.scalar(
        select(ProductVehicleFitment).where(
            ProductVehicleFitment.organization_id == user.organization_id,
            ProductVehicleFitment.product_id == product_id,
            ProductVehicleFitment.vehicle_id == vehicle.id,
        )
    )
    if existing_fitment is not None:
        if existing_fitment.is_active:
            raise HTTPException(
                status_code=409, detail="This product is already linked to that vehicle."
            )
        existing_fitment.start_year = payload.start_year
        existing_fitment.end_year = payload.end_year
        existing_fitment.source_name = payload.source_name
        existing_fitment.source_application = payload.source_application
        existing_fitment.notes = payload.notes
        existing_fitment.is_active = True
        _audit_catalog_change(
            session,
            user,
            shop_id,
            "catalog.product_fitment.restored",
            "product_vehicle_fitment",
            existing_fitment.id,
        )
        session.commit()
        session.refresh(existing_fitment)
        return _fitment_read(session, existing_fitment)

    fitment = ProductVehicleFitment(
        id=uuid4(),
        organization_id=user.organization_id,
        product_id=product_id,
        vehicle_id=vehicle.id,
        start_year=payload.start_year,
        end_year=payload.end_year,
        source_name=payload.source_name,
        source_application=payload.source_application,
        notes=payload.notes,
    )
    session.add(fitment)
    _audit_catalog_change(
        session,
        user,
        shop_id,
        "catalog.product_fitment.created",
        "product_vehicle_fitment",
        fitment.id,
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="This product is already linked to that vehicle."
        ) from None
    session.refresh(fitment)
    return _fitment_read(session, fitment)


@catalog_router.patch(
    "/products/{product_id}/fitments/{fitment_id}", response_model=ProductFitmentRead
)
def update_product_fitment(
    product_id: UUID,
    fitment_id: UUID,
    payload: ProductFitmentUpdate,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.product.write", session)
    fitment = session.scalar(
        select(ProductVehicleFitment).where(
            ProductVehicleFitment.id == fitment_id,
            ProductVehicleFitment.organization_id == user.organization_id,
            ProductVehicleFitment.product_id == product_id,
        )
    )
    if fitment is None:
        raise HTTPException(status_code=404, detail="Product fitment not found.")
    updates = payload.model_dump(exclude_unset=True)
    candidate_start = updates.get("start_year", fitment.start_year)
    candidate_end = updates.get("end_year", fitment.end_year)
    if (
        candidate_start is not None
        and candidate_end is not None
        and candidate_end < candidate_start
    ):
        raise HTTPException(status_code=422, detail="Fitment end year must not precede start year.")
    for field, value in updates.items():
        setattr(fitment, field, value)
    session.add(fitment)
    _audit_catalog_change(
        session,
        user,
        shop_id,
        "catalog.product_fitment.updated",
        "product_vehicle_fitment",
        fitment.id,
    )
    session.commit()
    session.refresh(fitment)
    return _fitment_read(session, fitment)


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
