from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_shop_permission
from app.api.schemas import (
    InventoryValuationRead,
    StockAlertRead,
    StocktakeCount,
    StocktakeCreate,
    StocktakeItemRead,
    StocktakeRead,
    ValuationLineRead,
)
from app.core.database import get_db
from app.models import (
    AuditLog,
    InventoryTransaction,
    InventoryTransactionLine,
    Product,
    Shop,
    StockBalance,
    StocktakingItem,
    StocktakingSession,
    StorageLocation,
    User,
)
from app.services.inventory import upsert_stock_balance_delta

inventory_admin_router = APIRouter()
ZERO = Decimal("0")


def _stocktake_read(stocktake: StocktakingSession, session: Session) -> StocktakeRead:
    rows = session.execute(
        select(StocktakingItem, Product, StorageLocation)
        .join(Product, Product.id == StocktakingItem.product_id)
        .join(StorageLocation, StorageLocation.id == StocktakingItem.storage_location_id)
        .where(StocktakingItem.session_id == stocktake.id)
        .order_by(Product.internal_reference, StorageLocation.location_code)
    )
    return StocktakeRead(
        id=stocktake.id,
        shop_id=stocktake.shop_id,
        status=stocktake.status,
        started_at=stocktake.started_at,
        completed_at=stocktake.completed_at,
        notes=stocktake.notes,
        items=[
            StocktakeItemRead(
                id=item.id,
                product_id=product.id,
                product_reference=product.internal_reference,
                product_designation=product.designation,
                location_id=location.id,
                location_code=location.location_code,
                expected_quantity=item.expected_quantity,
                counted_quantity=item.counted_quantity,
                discrepancy=item.discrepancy,
                notes=item.notes,
            )
            for item, product, location in rows
        ],
    )


@inventory_admin_router.get("/inventory/alerts", response_model=list[StockAlertRead])
def list_stock_alerts(
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "inventory.balance.read", session)
    quantities = (
        select(
            StockBalance.product_id.label("product_id"),
            func.sum(StockBalance.quantity).label("quantity"),
        )
        .where(
            StockBalance.organization_id == user.organization_id,
            StockBalance.shop_id == shop_id,
        )
        .group_by(StockBalance.product_id)
        .subquery()
    )
    rows = session.execute(
        select(Product, func.coalesce(quantities.c.quantity, 0))
        .outerjoin(quantities, quantities.c.product_id == Product.id)
        .where(
            Product.organization_id == user.organization_id,
            Product.is_active.is_(True),
            Product.minimum_stock.is_not(None),
            func.coalesce(quantities.c.quantity, 0) <= Product.minimum_stock,
        )
        .order_by(Product.internal_reference)
    )
    return [
        StockAlertRead(
            product_id=product.id,
            internal_reference=product.internal_reference,
            designation=product.designation,
            minimum_stock=product.minimum_stock,
            stock_quantity=quantity,
            shortage_quantity=max(ZERO, product.minimum_stock - quantity),
        )
        for product, quantity in rows
    ]


@inventory_admin_router.get("/inventory/valuation", response_model=InventoryValuationRead)
def get_inventory_valuation(
    shop_id: UUID,
    currency: str = Query(default="TND", min_length=3, max_length=3),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "inventory.balance.read", session)
    totals = (
        select(
            StockBalance.product_id.label("product_id"),
            func.sum(StockBalance.quantity).label("quantity"),
        )
        .where(
            StockBalance.organization_id == user.organization_id,
            StockBalance.shop_id == shop_id,
        )
        .group_by(StockBalance.product_id)
        .subquery()
    )
    rows = session.execute(
        select(Product, totals.c.quantity)
        .join(totals, totals.c.product_id == Product.id)
        .where(Product.organization_id == user.organization_id)
        .order_by(Product.internal_reference)
    )
    items = []
    total_valued = ZERO
    unpriced_quantity = ZERO
    for product, quantity in rows:
        estimated = None
        if product.purchase_price is None:
            unpriced_quantity += quantity
        else:
            estimated = quantity * product.purchase_price
            total_valued += estimated
        items.append(
            ValuationLineRead(
                product_id=product.id,
                internal_reference=product.internal_reference,
                designation=product.designation,
                quantity=quantity,
                purchase_price=product.purchase_price,
                estimated_value=estimated,
            )
        )
    return InventoryValuationRead(
        valuation_basis=(
            "On-hand quantity × current product purchase price; unpriced stock excluded."
        ),
        currency=currency.strip().upper(),
        total_valued=total_valued,
        unpriced_quantity=unpriced_quantity,
        items=items,
    )


@inventory_admin_router.post("/inventory/stocktakes", response_model=StocktakeRead, status_code=201)
def create_stocktake(
    payload: StocktakeCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, payload.shop_id, "inventory.stocktaking.write", session)
    if (
        session.scalar(
            select(Shop.id).where(
                Shop.id == payload.shop_id,
                Shop.organization_id == user.organization_id,
                Shop.is_active.is_(True),
            )
        )
        is None
    ):
        raise HTTPException(status_code=404, detail="Active shop not found.")
    active_stocktake = session.scalar(
        select(StocktakingSession.id).where(
            StocktakingSession.organization_id == user.organization_id,
            StocktakingSession.shop_id == payload.shop_id,
            StocktakingSession.status == "in_progress",
        )
    )
    if active_stocktake is not None:
        raise HTTPException(status_code=409, detail="This shop already has an active stocktake.")

    stocktake = StocktakingSession(
        id=uuid4(),
        organization_id=user.organization_id,
        shop_id=payload.shop_id,
        status="in_progress",
        started_by=user.id,
        notes=payload.notes.strip() if payload.notes else None,
    )
    session.add(stocktake)
    existing_balances = session.scalars(
        select(StockBalance).where(
            StockBalance.organization_id == user.organization_id,
            StockBalance.shop_id == payload.shop_id,
        )
    )
    items = [
        StocktakingItem(
            id=uuid4(),
            organization_id=user.organization_id,
            shop_id=payload.shop_id,
            session_id=stocktake.id,
            product_id=balance.product_id,
            storage_location_id=balance.storage_location_id,
            expected_quantity=balance.quantity,
        )
        for balance in existing_balances
    ]
    session.add_all(items)
    session.add(
        AuditLog(
            id=uuid4(),
            organization_id=user.organization_id,
            shop_id=payload.shop_id,
            user_id=user.id,
            action="inventory.stocktake.created",
            entity_type="stocktake",
            entity_id=stocktake.id,
            details={"snapshot_lines": len(items)},
        )
    )
    session.commit()
    session.refresh(stocktake)
    return _stocktake_read(stocktake, session)


@inventory_admin_router.get("/inventory/stocktakes/{stocktake_id}", response_model=StocktakeRead)
def get_stocktake(
    stocktake_id: UUID,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "inventory.stocktaking.read", session)
    stocktake = session.scalar(
        select(StocktakingSession).where(
            StocktakingSession.id == stocktake_id,
            StocktakingSession.organization_id == user.organization_id,
            StocktakingSession.shop_id == shop_id,
        )
    )
    if stocktake is None:
        raise HTTPException(status_code=404, detail="Stocktake not found.")
    return _stocktake_read(stocktake, session)


@inventory_admin_router.put(
    "/inventory/stocktakes/{stocktake_id}/items/{item_id}",
    response_model=StocktakeItemRead,
)
def count_stocktake_item(
    stocktake_id: UUID,
    item_id: UUID,
    shop_id: UUID,
    payload: StocktakeCount,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "inventory.stocktaking.write", session)
    stocktake = session.scalar(
        select(StocktakingSession).where(
            StocktakingSession.id == stocktake_id,
            StocktakingSession.organization_id == user.organization_id,
            StocktakingSession.shop_id == shop_id,
        )
    )
    if stocktake is None:
        raise HTTPException(status_code=404, detail="Stocktake not found.")
    if stocktake.status != "in_progress":
        raise HTTPException(status_code=409, detail="This stocktake is no longer editable.")
    item = session.scalar(
        select(StocktakingItem).where(
            StocktakingItem.id == item_id,
            StocktakingItem.session_id == stocktake.id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Stocktake line not found.")
    item.counted_quantity = payload.counted_quantity
    item.discrepancy = payload.counted_quantity - item.expected_quantity
    item.notes = payload.notes.strip() if payload.notes else None
    session.commit()
    product = session.get(Product, item.product_id)
    location = session.get(StorageLocation, item.storage_location_id)
    return StocktakeItemRead(
        id=item.id,
        product_id=item.product_id,
        product_reference=product.internal_reference,
        product_designation=product.designation,
        location_id=item.storage_location_id,
        location_code=location.location_code,
        expected_quantity=item.expected_quantity,
        counted_quantity=item.counted_quantity,
        discrepancy=item.discrepancy,
        notes=item.notes,
    )


@inventory_admin_router.post(
    "/inventory/stocktakes/{stocktake_id}/post", response_model=StocktakeRead
)
def post_stocktake(
    stocktake_id: UUID,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "inventory.stocktaking.write", session)
    stocktake = session.scalar(
        select(StocktakingSession)
        .where(
            StocktakingSession.id == stocktake_id,
            StocktakingSession.organization_id == user.organization_id,
            StocktakingSession.shop_id == shop_id,
        )
        .with_for_update()
    )
    if stocktake is None:
        raise HTTPException(status_code=404, detail="Stocktake not found.")
    if stocktake.status != "in_progress":
        raise HTTPException(status_code=409, detail="This stocktake is no longer editable.")
    items = list(
        session.scalars(
            select(StocktakingItem)
            .where(StocktakingItem.session_id == stocktake.id)
            .order_by(StocktakingItem.product_id, StocktakingItem.storage_location_id)
            .with_for_update()
        )
    )
    if not items:
        raise HTTPException(status_code=409, detail="There are no stock lines to post.")
    if any(item.counted_quantity is None for item in items):
        raise HTTPException(status_code=409, detail="Count every stock line before posting.")

    transaction = InventoryTransaction(
        id=uuid4(),
        organization_id=user.organization_id,
        shop_id=shop_id,
        transaction_type="adjustment",
        status="posted",
        reference_number=f"STOCKTAKE-{stocktake.id}",
        reason="Physical stocktake reconciliation",
        created_by=user.id,
        posted_by=user.id,
        transaction_date=datetime.now(UTC),
        posted_at=datetime.now(UTC),
    )
    session.add(transaction)
    try:
        for index, item in enumerate(items, start=1):
            balance = session.scalar(
                select(StockBalance)
                .where(
                    StockBalance.shop_id == shop_id,
                    StockBalance.product_id == item.product_id,
                    StockBalance.storage_location_id == item.storage_location_id,
                )
                .with_for_update()
            )
            current_quantity = balance.quantity if balance is not None else ZERO
            delta = item.counted_quantity - current_quantity
            if delta == ZERO:
                continue
            product = session.get(Product, item.product_id)
            source_location_id = item.storage_location_id if delta < 0 else None
            destination_location_id = item.storage_location_id if delta > 0 else None
            session.add(
                InventoryTransactionLine(
                    id=uuid4(),
                    organization_id=user.organization_id,
                    shop_id=shop_id,
                    transaction_id=transaction.id,
                    line_number=index,
                    product_id=item.product_id,
                    source_location_id=source_location_id,
                    destination_location_id=destination_location_id,
                    quantity=abs(delta),
                    unit_id=product.unit_id,
                    notes=f"Physical count {stocktake.id}",
                )
            )
            if not upsert_stock_balance_delta(
                session,
                {
                    "organization_id": user.organization_id,
                    "shop_id": shop_id,
                    "product_id": item.product_id,
                    "storage_location_id": item.storage_location_id,
                    "quantity": delta,
                    "updated_at": datetime.now(UTC),
                },
            ):
                raise HTTPException(status_code=409, detail="Stock changed; repeat the count.")
        stocktake.status = "posted"
        stocktake.completed_by = user.id
        stocktake.completed_at = datetime.now(UTC)
        stocktake.adjustment_transaction_id = transaction.id
        session.add(
            AuditLog(
                id=uuid4(),
                organization_id=user.organization_id,
                shop_id=shop_id,
                user_id=user.id,
                action="inventory.stocktake.posted",
                entity_type="stocktake",
                entity_id=stocktake.id,
                details={"transaction_id": str(transaction.id), "line_count": len(items)},
            )
        )
        session.commit()
    except HTTPException:
        session.rollback()
        raise
    session.refresh(stocktake)
    return _stocktake_read(stocktake, session)
