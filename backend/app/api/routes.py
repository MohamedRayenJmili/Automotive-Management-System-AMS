import ipaddress
import logging
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.api.catalog_routes import catalog_router
from app.api.commerce_routes import commerce_router
from app.api.dependencies import (
    get_current_user,
    get_user_shop_ids,
    is_administrator,
    require_shop_permission,
)
from app.api.import_routes import import_router
from app.api.inventory_admin_routes import inventory_admin_router
from app.api.pdf_routes import pdf_router
from app.api.reports_routes import reports_router
from app.api.schemas import (
    AdminPasswordReset,
    InventoryMovementCreate,
    InventoryMovementRead,
    InventoryTransactionRead,
    LocationCreate,
    LocationRead,
    LoginRequest,
    LoginResponse,
    ProductCreate,
    ProductList,
    ProductRead,
    ProductUpdate,
    StockBalanceRead,
    UnitRead,
    UserCreate,
    UserSummary,
)
from app.bootstrap import OWNER_PERMISSIONS
from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models import (
    AuditLog,
    Brand,
    Category,
    InventoryTransaction,
    InventoryTransactionLine,
    Permission,
    Product,
    ProductVehicleFitment,
    Role,
    RolePermission,
    Shop,
    StockBalance,
    StorageLocation,
    Unit,
    User,
    UserShopRole,
    Vehicle,
)
from app.services.catalog import vehicle_summary
from app.services.inventory import upsert_stock_balance_delta

api_router = APIRouter()
logger = logging.getLogger(__name__)


@api_router.get("/health")
def health(session: Session = Depends(get_db)):
    session.execute(text("SELECT 1"))
    return {"status": "ok"}


@api_router.post("/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest, session: Session = Depends(get_db)):
    matches = list(
        session.scalars(
            select(User).where(func.lower(User.username) == payload.username.strip().lower())
        )
    )
    if len(matches) != 1 or not matches[0].is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password."
        )
    user = matches[0]
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password."
        )
    user.last_login_at = datetime.now(UTC)
    session.commit()
    shops = get_user_shop_ids(user, session)
    return LoginResponse(
        access_token=create_access_token(user.id),
        user=UserSummary(
            id=user.id,
            username=user.username,
            full_name=user.full_name,
            organization_id=user.organization_id,
            is_admin=is_administrator(user, session),
        ),
        shops=shops,
    )


@api_router.post("/auth/admin-password-reset")
def reset_admin_password(
    payload: AdminPasswordReset,
    request: Request,
    session: Session = Depends(get_db),
):
    client_host = request.client.host if request.client else ""
    try:
        is_local_request = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        is_local_request = False
    if settings.environment.lower() != "development" or not is_local_request:
        raise HTTPException(
            status_code=403,
            detail="Administrator password recovery is available only in local development.",
        )

    username = settings.bootstrap_admin_username.strip()
    user = session.scalar(select(User).where(func.lower(User.username) == username.lower()))
    if user is None or not user.is_active or not is_administrator(user, session):
        raise HTTPException(
            status_code=404,
            detail="The configured active administrator account was not found.",
        )

    user.password_hash = hash_password(payload.new_password)
    session.add(
        AuditLog(
            id=uuid4(),
            organization_id=user.organization_id,
            user_id=user.id,
            action="user.admin_password_reset",
            entity_type="user",
            entity_id=user.id,
            details={"source": "local_development_recovery"},
        )
    )
    session.commit()
    return {"status": "ok"}


@api_router.post("/users", response_model=UserSummary, status_code=201)
def create_user(
    payload: UserCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    if not is_administrator(user, session):
        raise HTTPException(status_code=403, detail="Only administrators can create accounts.")

    if payload.shop_id not in get_user_shop_ids(user, session):
        raise HTTPException(status_code=403, detail="You cannot assign accounts to this shop.")
    shop = session.scalar(
        select(Shop).where(
            Shop.id == payload.shop_id,
            Shop.organization_id == user.organization_id,
            Shop.is_active.is_(True),
        )
    )
    if shop is None:
        raise HTTPException(status_code=404, detail="Active shop not found.")

    username = payload.username.strip()
    existing_user = session.scalar(
        select(User.id).where(
            User.organization_id == user.organization_id,
            func.lower(User.username) == username.lower(),
        )
    )
    if existing_user is not None:
        raise HTTPException(status_code=409, detail="Username is already in use.")

    role = session.scalar(
        select(Role).where(
            Role.organization_id == user.organization_id,
            func.lower(Role.name) == "staff",
        )
    )
    if role is None:
        role = Role(
            id=uuid4(),
            organization_id=user.organization_id,
            name="Staff",
            description="Standard inventory access",
            is_active=True,
        )
        session.add(role)
        session.flush()

    staff_permission_codes = [code for code, _ in OWNER_PERMISSIONS if code != "system.audit.read"]
    permissions = list(
        session.scalars(select(Permission).where(Permission.code.in_(staff_permission_codes)))
    )
    if len(permissions) != len(staff_permission_codes):
        raise RuntimeError("Inventory permissions are not initialized.")
    existing_permission_ids = set(
        session.scalars(
            select(RolePermission.permission_id).where(RolePermission.role_id == role.id)
        )
    )
    session.add_all(
        RolePermission(role_id=role.id, permission_id=permission.id)
        for permission in permissions
        if permission.id not in existing_permission_ids
    )

    created_user = User(
        id=uuid4(),
        organization_id=user.organization_id,
        username=username,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        is_active=True,
    )
    session.add(created_user)
    session.flush()
    session.add(
        UserShopRole(
            organization_id=user.organization_id,
            user_id=created_user.id,
            shop_id=shop.id,
            role_id=role.id,
            assigned_by=user.id,
        )
    )
    session.add(
        AuditLog(
            id=uuid4(),
            organization_id=user.organization_id,
            shop_id=shop.id,
            user_id=user.id,
            action="user.created",
            entity_type="user",
            entity_id=created_user.id,
            details={"username": username, "role": "Staff"},
        )
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Username is already in use.") from None
    return UserSummary(
        id=created_user.id,
        username=created_user.username,
        full_name=created_user.full_name,
        organization_id=created_user.organization_id,
        is_admin=False,
    )


@api_router.get("/auth/me", response_model=UserSummary)
def me(user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    return UserSummary(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        organization_id=user.organization_id,
        is_admin=is_administrator(user, session),
    )


@api_router.get("/units", response_model=list[UnitRead])
def list_units(
    _: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return list(session.scalars(select(Unit).where(Unit.is_active.is_(True)).order_by(Unit.name)))


def _require_shop(
    user: User,
    shop_id: UUID,
    permission: str,
    session: Session,
) -> None:
    require_shop_permission(user, shop_id, permission, session)


def _product_read(
    session: Session,
    product: Product,
    shop_id: UUID,
    stock_quantity: Decimal | None = None,
    vehicle_summaries: list[str] | None = None,
) -> ProductRead:
    brand = session.get(Brand, product.brand_id) if product.brand_id else None
    unit = session.get(Unit, product.unit_id)
    return ProductRead(
        id=product.id,
        internal_reference=product.internal_reference,
        designation=product.designation,
        brand_id=product.brand_id,
        brand_name=brand.name if brand else None,
        category_id=product.category_id,
        unit_id=product.unit_id,
        unit_code=unit.code if unit else None,
        description=product.description,
        minimum_stock=product.minimum_stock,
        purchase_price=product.purchase_price,
        sale_price=product.sale_price,
        sale_price_ttc=product.sale_price_ttc,
        sale_tax_rate=product.sale_tax_rate,
        notes=product.notes,
        is_active=product.is_active,
        stock_quantity=stock_quantity
        if stock_quantity is not None
        else session.scalar(
            select(func.coalesce(func.sum(StockBalance.quantity), 0)).where(
                StockBalance.organization_id == product.organization_id,
                StockBalance.shop_id == shop_id,
                StockBalance.product_id == product.id,
            )
        ),
        vehicle_summaries=vehicle_summaries
        if vehicle_summaries is not None
        else _product_vehicle_summaries(session, product.organization_id, [product.id]).get(
            product.id, []
        ),
        created_at=product.created_at,
    )


def _product_vehicle_summaries(
    session: Session, organization_id: UUID, product_ids: list[UUID]
) -> dict[UUID, list[str]]:
    if not product_ids:
        return {}
    rows = session.execute(
        select(ProductVehicleFitment.product_id, Vehicle)
        .join(
            Vehicle,
            (Vehicle.id == ProductVehicleFitment.vehicle_id)
            & (Vehicle.organization_id == ProductVehicleFitment.organization_id),
        )
        .where(
            ProductVehicleFitment.organization_id == organization_id,
            ProductVehicleFitment.product_id.in_(product_ids),
            ProductVehicleFitment.is_active.is_(True),
            Vehicle.is_active.is_(True),
        )
        .order_by(Vehicle.make, Vehicle.model, Vehicle.generation)
    )
    summaries: dict[UUID, list[str]] = {}
    for product_id, vehicle in rows:
        summaries.setdefault(product_id, []).append(vehicle_summary(vehicle))
    return summaries


@api_router.get("/products", response_model=ProductList)
def list_products(
    shop_id: UUID,
    search: str | None = Query(default=None, max_length=200),
    include_archived: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    _require_shop(user, shop_id, "catalog.product.read", session)
    filters = [Product.organization_id == user.organization_id]
    if not include_archived:
        filters.append(Product.is_active.is_(True))
    if search and search.strip():
        term = f"%{search.strip()}%"
        matching_brands = select(Brand.id).where(
            Brand.organization_id == user.organization_id,
            Brand.name.ilike(term),
        )
        filters.append(
            or_(
                Product.internal_reference.ilike(term),
                Product.designation.ilike(term),
                Product.brand_id.in_(matching_brands),
            )
        )

    total = session.scalar(select(func.count()).select_from(Product).where(*filters)) or 0
    products = list(
        session.scalars(
            select(Product)
            .where(*filters)
            .order_by(Product.internal_reference)
            .limit(limit)
            .offset(offset)
        )
    )
    product_ids = [product.id for product in products]
    summaries = _product_vehicle_summaries(session, user.organization_id, product_ids)
    items = [
        _product_read(
            session,
            product,
            shop_id,
            vehicle_summaries=summaries.get(product.id, []),
        )
        for product in products
    ]
    return ProductList(items=items, total=total, limit=limit, offset=offset)


@api_router.post("/products", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    _require_shop(user, shop_id, "catalog.product.write", session)
    unit = session.get(Unit, payload.unit_id)
    if unit is None or not unit.is_active:
        raise HTTPException(status_code=422, detail="Unknown unit.")
    if (
        payload.brand_id
        and session.scalar(
            select(Brand.id).where(
                Brand.id == payload.brand_id,
                Brand.organization_id == user.organization_id,
                Brand.is_active.is_(True),
            )
        )
        is None
    ):
        raise HTTPException(status_code=422, detail="Unknown brand.")
    if (
        payload.category_id
        and session.scalar(
            select(Category.id).where(
                Category.id == payload.category_id,
                Category.organization_id == user.organization_id,
                Category.is_active.is_(True),
            )
        )
        is None
    ):
        raise HTTPException(status_code=422, detail="Unknown category.")
    duplicate_reference = session.scalar(
        select(Product.id).where(
            Product.organization_id == user.organization_id,
            func.lower(Product.internal_reference) == payload.internal_reference.lower(),
        )
    )
    if duplicate_reference is not None:
        raise HTTPException(status_code=409, detail="Internal reference is already in use.")

    product = Product(
        id=uuid4(),
        organization_id=user.organization_id,
        internal_reference=payload.internal_reference.strip(),
        designation=payload.designation.strip(),
        unit_id=payload.unit_id,
        brand_id=payload.brand_id,
        category_id=payload.category_id,
        description=payload.description,
        minimum_stock=payload.minimum_stock,
        purchase_price=payload.purchase_price,
        sale_price=payload.sale_price,
        sale_price_ttc=payload.sale_price_ttc,
        sale_tax_rate=payload.sale_tax_rate,
        notes=payload.notes,
    )
    session.add(product)
    session.add(
        AuditLog(
            id=uuid4(),
            organization_id=user.organization_id,
            shop_id=shop_id,
            user_id=user.id,
            action="catalog.product.created",
            entity_type="product",
            entity_id=product.id,
            details={"reference": product.internal_reference},
        )
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="Internal reference is already in use."
        ) from None
    session.refresh(product)
    return _product_read(session, product, shop_id, Decimal("0"))


@api_router.get("/products/{product_id}", response_model=ProductRead)
def get_product(
    product_id: UUID,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    _require_shop(user, shop_id, "catalog.product.read", session)
    product = session.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.organization_id == user.organization_id,
        )
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    return _product_read(session, product, shop_id)


@api_router.patch("/products/{product_id}", response_model=ProductRead)
def update_product(
    product_id: UUID,
    payload: ProductUpdate,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    _require_shop(user, shop_id, "catalog.product.write", session)
    product = session.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.organization_id == user.organization_id,
        )
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    updates = payload.model_dump(exclude_unset=True)
    if "sale_price" in updates and "sale_price_ttc" not in updates:
        updates["sale_price_ttc"] = None
        updates["sale_tax_rate"] = None
    for relationship_name, model in (("brand_id", Brand), ("category_id", Category)):
        related_id = updates.get(relationship_name)
        if (
            related_id is not None
            and session.scalar(
                select(model.id).where(
                    model.id == related_id,
                    model.organization_id == user.organization_id,
                    model.is_active.is_(True),
                )
            )
            is None
        ):
            raise HTTPException(status_code=422, detail=f"Unknown {relationship_name[:-3]}.")
    for field, value in updates.items():
        setattr(product, field, value.strip() if isinstance(value, str) else value)
    session.add(
        AuditLog(
            id=uuid4(),
            organization_id=user.organization_id,
            shop_id=shop_id,
            user_id=user.id,
            action="catalog.product.updated",
            entity_type="product",
            entity_id=product.id,
            details={"fields": sorted(updates)},
        )
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="Product update conflicts with existing data."
        ) from None
    session.refresh(product)
    return _product_read(session, product, shop_id)


@api_router.get("/locations", response_model=list[LocationRead])
def list_locations(
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    _require_shop(user, shop_id, "inventory.location.read", session)
    locations = session.scalars(
        select(StorageLocation)
        .where(
            StorageLocation.organization_id == user.organization_id,
            StorageLocation.shop_id == shop_id,
            StorageLocation.is_active.is_(True),
        )
        .order_by(StorageLocation.location_code)
    )
    return list(locations)


@api_router.post("/locations", response_model=LocationRead, status_code=status.HTTP_201_CREATED)
def create_location(
    payload: LocationCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    _require_shop(user, payload.shop_id, "inventory.location.write", session)
    duplicate_location = session.scalar(
        select(StorageLocation.id).where(
            StorageLocation.organization_id == user.organization_id,
            StorageLocation.shop_id == payload.shop_id,
            func.lower(StorageLocation.location_code) == payload.location_code.lower(),
        )
    )
    if duplicate_location is not None:
        raise HTTPException(status_code=409, detail="Location code is already in use.")
    if payload.parent_location_id:
        parent = session.scalar(
            select(StorageLocation.id).where(
                StorageLocation.id == payload.parent_location_id,
                StorageLocation.organization_id == user.organization_id,
                StorageLocation.shop_id == payload.shop_id,
                StorageLocation.is_active.is_(True),
            )
        )
        if parent is None:
            raise HTTPException(status_code=422, detail="Parent location must belong to this shop.")
    location = StorageLocation(
        id=uuid4(),
        organization_id=user.organization_id,
        shop_id=payload.shop_id,
        parent_location_id=payload.parent_location_id,
        location_code=payload.location_code.strip(),
        name=payload.name.strip(),
        location_type=payload.location_type,
        description=payload.description,
        is_active=True,
    )
    session.add(location)
    session.add(
        AuditLog(
            id=uuid4(),
            organization_id=user.organization_id,
            shop_id=payload.shop_id,
            user_id=user.id,
            action="inventory.location.created",
            entity_type="storage_location",
            entity_id=location.id,
            details={"location_code": location.location_code},
        )
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Location code is already in use.") from None
    return location


@api_router.post(
    "/inventory/transactions", response_model=InventoryTransactionRead, status_code=201
)
def post_inventory_transaction(
    payload: InventoryMovementCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    _require_shop(user, payload.shop_id, "inventory.transaction.post", session)
    product = session.scalar(
        select(Product).where(
            Product.id == payload.product_id,
            Product.organization_id == user.organization_id,
            Product.is_active.is_(True),
        )
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Active product not found.")

    location_ids = {
        location_id
        for location_id in (payload.source_location_id, payload.destination_location_id)
        if location_id is not None
    }
    locations = {
        location.id: location
        for location in session.scalars(
            select(StorageLocation)
            .where(
                StorageLocation.id.in_(location_ids),
                StorageLocation.organization_id == user.organization_id,
                StorageLocation.shop_id == payload.shop_id,
                StorageLocation.is_active.is_(True),
            )
            .with_for_update()
        )
    }
    if len(locations) != len(location_ids):
        raise HTTPException(
            status_code=422, detail="All locations must be active and belong to this shop."
        )

    effects: dict[UUID, Decimal] = {}
    if payload.source_location_id is not None:
        effects[payload.source_location_id] = (
            effects.get(payload.source_location_id, Decimal("0")) - payload.quantity
        )
    if payload.destination_location_id is not None:
        effects[payload.destination_location_id] = (
            effects.get(payload.destination_location_id, Decimal("0")) + payload.quantity
        )

    balances = {}
    for location_id in sorted(effects, key=str):
        balance = session.scalar(
            select(StockBalance)
            .where(
                StockBalance.shop_id == payload.shop_id,
                StockBalance.product_id == product.id,
                StockBalance.storage_location_id == location_id,
            )
            .with_for_update()
        )
        balances[location_id] = balance
        if balance is None and effects[location_id] < 0:
            raise HTTPException(status_code=409, detail="Insufficient stock at source location.")
        if balance is not None and balance.quantity + effects[location_id] < 0:
            raise HTTPException(status_code=409, detail="Insufficient stock at source location.")

    transaction = InventoryTransaction(
        id=uuid4(),
        organization_id=user.organization_id,
        shop_id=payload.shop_id,
        transaction_type=payload.transaction_type,
        status="posted",
        reference_number=payload.reference_number.strip() if payload.reference_number else None,
        reason=payload.reason.strip() if payload.reason else None,
        created_by=user.id,
        posted_by=user.id,
        transaction_date=payload.transaction_date or datetime.now(UTC),
        posted_at=datetime.now(UTC),
    )
    line = InventoryTransactionLine(
        id=uuid4(),
        organization_id=user.organization_id,
        shop_id=payload.shop_id,
        transaction_id=transaction.id,
        line_number=1,
        product_id=product.id,
        source_location_id=payload.source_location_id,
        destination_location_id=payload.destination_location_id,
        quantity=payload.quantity,
        unit_id=product.unit_id,
    )
    audit_log = AuditLog(
        id=uuid4(),
        organization_id=user.organization_id,
        shop_id=payload.shop_id,
        user_id=user.id,
        action="inventory.transaction.posted",
        entity_type="inventory_transaction",
        entity_id=transaction.id,
        details={
            "transaction_type": payload.transaction_type,
            "product_id": str(product.id),
            "quantity": str(payload.quantity),
        },
    )
    session.add_all((transaction, line, audit_log))
    try:
        for location_id, delta in sorted(effects.items(), key=lambda item: str(item[0])):
            if not upsert_stock_balance_delta(
                session,
                {
                    "organization_id": user.organization_id,
                    "shop_id": payload.shop_id,
                    "product_id": product.id,
                    "storage_location_id": location_id,
                    "quantity": delta,
                    "updated_at": datetime.now(UTC),
                },
            ):
                raise HTTPException(
                    status_code=409, detail="Insufficient stock at source location."
                )
        session.commit()
    except HTTPException:
        session.rollback()
        raise
    except IntegrityError as error:
        session.rollback()
        logger.exception("Inventory transaction failed a database integrity constraint.")
        raise HTTPException(
            status_code=409,
            detail="Inventory operation conflicts with current stock or an existing reference.",
        ) from error
    except Exception:
        session.rollback()
        raise

    return InventoryTransactionRead(
        id=transaction.id,
        transaction_type=transaction.transaction_type,
        status=transaction.status,
        transaction_date=transaction.transaction_date,
        posted_at=transaction.posted_at,
        line=InventoryMovementRead(
            transaction_id=transaction.id,
            transaction_type=transaction.transaction_type,
            status=transaction.status,
            product_id=product.id,
            product_reference=product.internal_reference,
            product_designation=product.designation,
            quantity=payload.quantity,
            source_location_id=payload.source_location_id,
            source_location_code=(
                locations[payload.source_location_id].location_code
                if payload.source_location_id
                else None
            ),
            destination_location_id=payload.destination_location_id,
            destination_location_code=(
                locations[payload.destination_location_id].location_code
                if payload.destination_location_id
                else None
            ),
            reference_number=transaction.reference_number,
            reason=transaction.reason,
            transaction_date=transaction.transaction_date,
            posted_at=transaction.posted_at,
        ),
    )


@api_router.get("/inventory/balances", response_model=list[StockBalanceRead])
def list_stock_balances(
    shop_id: UUID,
    search: str | None = Query(default=None, max_length=200),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    _require_shop(user, shop_id, "inventory.balance.read", session)
    query = (
        select(StockBalance, Product, StorageLocation)
        .join(Product, Product.id == StockBalance.product_id)
        .join(StorageLocation, StorageLocation.id == StockBalance.storage_location_id)
        .where(
            StockBalance.organization_id == user.organization_id,
            StockBalance.shop_id == shop_id,
            Product.is_active.is_(True),
        )
    )
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                Product.internal_reference.ilike(term),
                Product.designation.ilike(term),
                StorageLocation.location_code.ilike(term),
                StorageLocation.name.ilike(term),
            )
        )
    return [
        StockBalanceRead(
            product_id=product.id,
            product_reference=product.internal_reference,
            product_designation=product.designation,
            location_id=location.id,
            location_code=location.location_code,
            location_name=location.name,
            quantity=balance.quantity,
            minimum_stock=product.minimum_stock,
        )
        for balance, product, location in session.execute(
            query.order_by(Product.internal_reference, StorageLocation.location_code)
        )
    ]


@api_router.get("/inventory/movements", response_model=list[InventoryMovementRead])
def list_inventory_movements(
    shop_id: UUID,
    product_id: UUID | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    _require_shop(user, shop_id, "inventory.balance.read", session)
    source_location = aliased(StorageLocation)
    destination_location = aliased(StorageLocation)
    query = (
        select(
            InventoryTransaction,
            InventoryTransactionLine,
            Product,
            source_location,
            destination_location,
        )
        .join(
            InventoryTransactionLine,
            InventoryTransactionLine.transaction_id == InventoryTransaction.id,
        )
        .join(Product, Product.id == InventoryTransactionLine.product_id)
        .outerjoin(
            source_location,
            source_location.id == InventoryTransactionLine.source_location_id,
        )
        .outerjoin(
            destination_location,
            destination_location.id == InventoryTransactionLine.destination_location_id,
        )
        .where(
            InventoryTransaction.organization_id == user.organization_id,
            InventoryTransaction.shop_id == shop_id,
            InventoryTransaction.status == "posted",
        )
    )
    if product_id is not None:
        query = query.where(InventoryTransactionLine.product_id == product_id)
    rows = session.execute(
        query.order_by(InventoryTransaction.transaction_date.desc()).limit(limit)
    )
    return [
        InventoryMovementRead(
            transaction_id=transaction.id,
            transaction_type=transaction.transaction_type,
            status=transaction.status,
            product_id=product.id,
            product_reference=product.internal_reference,
            product_designation=product.designation,
            quantity=line.quantity,
            source_location_id=line.source_location_id,
            source_location_code=source_location.location_code if source_location else None,
            destination_location_id=line.destination_location_id,
            destination_location_code=destination_location.location_code
            if destination_location
            else None,
            reference_number=transaction.reference_number,
            reason=transaction.reason,
            transaction_date=transaction.transaction_date,
            posted_at=transaction.posted_at,
        )
        for transaction, line, product, source_location, destination_location in rows
    ]


# Keep the API resources in focused modules while retaining one `/api` mount point.
api_router.include_router(catalog_router)
api_router.include_router(commerce_router)
api_router.include_router(inventory_admin_router)
api_router.include_router(import_router)
api_router.include_router(pdf_router)
api_router.include_router(reports_router)
