import logging
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_shop_permission
from app.api.schemas import (
    BusinessDocumentCreate,
    BusinessDocumentRead,
    DocumentLineCreate,
    DocumentLineRead,
    PaymentCreate,
    PaymentRead,
    PaymentReverse,
    ThirdPartyCreate,
    ThirdPartyRead,
    ThirdPartyUpdate,
)
from app.core.database import get_db
from app.models import (
    AuditLog,
    BusinessDocument,
    BusinessDocumentLine,
    DocumentSequence,
    InventoryTransaction,
    InventoryTransactionLine,
    Payment,
    Product,
    Shop,
    StockBalance,
    StorageLocation,
    ThirdParty,
    User,
)
from app.services.inventory import upsert_stock_balance_delta

commerce_router = APIRouter()
logger = logging.getLogger(__name__)
MONEY_SCALE = Decimal("0.001")
ZERO = Decimal("0")
MINIMUM_PROFIT_FACTOR = Decimal("1.10")
PAYMENT_METHODS = {"cash", "card", "bank_transfer", "cheque", "other"}


def _money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_SCALE, rounding=ROUND_HALF_UP)


def _validate_minimum_profit(
    lines: list[BusinessDocumentLine],
    user: User,
    session: Session,
    tax_mode: str,
) -> None:
    price_basis = "HT" if tax_mode == "assujetti" else "TTC"
    products = {
        product.id: product
        for product in session.scalars(
            select(Product)
            .where(
                Product.id.in_({line.product_id for line in lines}),
                Product.organization_id == user.organization_id,
                Product.is_active.is_(True),
            )
            .order_by(Product.id)
            .with_for_update()
        )
    }
    for line in lines:
        product = products.get(line.product_id)
        if product is None:
            raise HTTPException(status_code=409, detail="A document product is no longer active.")
        if product.purchase_price is None:
            if line.discount_amount > ZERO:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"{product.internal_reference} has no recorded purchase price; "
                        "a remise cannot be applied until its cost is known."
                    ),
                )
            continue
        minimum_revenue = _money(
            line.quantity * product.purchase_price * MINIMUM_PROFIT_FACTOR
        )
        if line.taxable_amount < minimum_revenue:
            raise HTTPException(
                status_code=422,
                detail=(
                    f"{product.internal_reference} must sell for at least "
                    f"{_money(product.purchase_price * MINIMUM_PROFIT_FACTOR)} per unit "
                    f"{price_basis} to preserve the 10% minimum profit."
                ),
            )


def _audit(
    session: Session,
    user: User,
    shop_id: UUID | None,
    action: str,
    entity_type: str,
    entity_id: UUID,
    details: dict | None = None,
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
            details=details or {},
        )
    )


def _get_shop(shop_id: UUID, user: User, session: Session) -> Shop:
    shop = session.scalar(
        select(Shop).where(
            Shop.id == shop_id,
            Shop.organization_id == user.organization_id,
            Shop.is_active.is_(True),
        )
    )
    if shop is None:
        raise HTTPException(status_code=404, detail="Active shop not found.")
    return shop


def _document_or_404(
    document_id: UUID, shop_id: UUID, user: User, session: Session
) -> BusinessDocument:
    document = session.scalar(
        select(BusinessDocument).where(
            BusinessDocument.id == document_id,
            BusinessDocument.organization_id == user.organization_id,
            BusinessDocument.shop_id == shop_id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return document


def _paid_amount(document: BusinessDocument, session: Session) -> Decimal:
    return (
        session.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0)).where(
                Payment.organization_id == document.organization_id,
                Payment.shop_id == document.shop_id,
                Payment.document_id == document.id,
                Payment.status == "posted",
            )
        )
        or ZERO
    )


def _document_read(document: BusinessDocument, session: Session) -> BusinessDocumentRead:
    lines = list(
        session.scalars(
            select(BusinessDocumentLine)
            .where(BusinessDocumentLine.document_id == document.id)
            .order_by(BusinessDocumentLine.line_number)
        )
    )
    paid = _paid_amount(document, session)
    outstanding = max(ZERO, document.total_amount - paid)
    payment_status = (
        "unpaid" if paid == ZERO else "paid" if outstanding == ZERO else "partially_paid"
    )
    return BusinessDocumentRead(
        id=document.id,
        shop_id=document.shop_id,
        document_type=document.document_type,
        status=document.status,
        document_number=document.document_number,
        third_party_id=document.third_party_id,
        currency=document.currency,
        tax_regime=document.tax_regime,
        tax_mode=document.tax_mode,
        settlement_method=document.settlement_method,
        reference_number=document.reference_number,
        document_date=document.document_date,
        subtotal=document.subtotal,
        discount_percent=document.discount_percent,
        discount_amount=document.discount_amount,
        tax_amount=document.tax_amount,
        stamp_amount=document.stamp_amount,
        total_amount=document.total_amount,
        paid_amount=paid,
        outstanding_amount=outstanding,
        payment_status=payment_status,
        lines=[DocumentLineRead.model_validate(line, from_attributes=True) for line in lines],
    )


def _validate_party_for_document(
    party_id: UUID | None, document_type: str, user: User, session: Session
) -> ThirdParty | None:
    if party_id is None:
        if document_type == "purchase":
            raise HTTPException(status_code=422, detail="Purchases require a supplier.")
        return None
    party = session.scalar(
        select(ThirdParty).where(
            ThirdParty.id == party_id,
            ThirdParty.organization_id == user.organization_id,
            ThirdParty.is_active.is_(True),
        )
    )
    if party is None:
        raise HTTPException(status_code=422, detail="Active customer or supplier not found.")
    expected_type = "supplier" if document_type == "purchase" else "customer"
    if party.party_type not in (expected_type, "both"):
        raise HTTPException(status_code=422, detail=f"This document requires a {expected_type}.")
    return party


def _replace_document_lines(
    document: BusinessDocument,
    payload: BusinessDocumentCreate,
    user: User,
    session: Session,
) -> list[BusinessDocumentLine]:
    if payload.document_type != document.document_type:
        raise HTTPException(status_code=422, detail="Document type cannot be changed.")
    if payload.document_type != "sale" and payload.settlement_method is not None:
        raise HTTPException(
            status_code=422, detail="Only sales can have a settlement method."
        )
    if payload.tax_mode == "non_assujetti" and any(
        line.tax_rate != ZERO for line in payload.lines
    ):
        raise HTTPException(
            status_code=422,
            detail="Non-assujetti documents cannot include TVA rates.",
        )
    _validate_party_for_document(payload.third_party_id, document.document_type, user, session)
    # Drafts are editable; snapshot product labels and prices so validated history is stable.
    session.query(BusinessDocumentLine).filter(
        BusinessDocumentLine.document_id == document.id
    ).delete(synchronize_session=False)

    raw_lines: list[tuple[DocumentLineCreate, Product, Decimal, Decimal]] = []
    subtotal = ZERO
    for line in payload.lines:
        product = session.scalar(
            select(Product).where(
                Product.id == line.product_id,
                Product.organization_id == user.organization_id,
                Product.is_active.is_(True),
            )
        )
        if product is None:
            raise HTTPException(
                status_code=422, detail="A document product is inactive or unknown."
            )
        is_outgoing = document.document_type in ("sale", "quote")
        expected_location = (
            line.source_location_id if is_outgoing else line.destination_location_id
        )
        forbidden_location = (
            line.destination_location_id if is_outgoing else line.source_location_id
        )
        if expected_location is None or forbidden_location is not None:
            action = "source" if is_outgoing else "destination"
            raise HTTPException(
                status_code=422,
                detail=f"Each document line requires only its {action} location.",
            )
        location = session.scalar(
            select(StorageLocation).where(
                StorageLocation.id == expected_location,
                StorageLocation.organization_id == user.organization_id,
                StorageLocation.shop_id == document.shop_id,
                StorageLocation.is_active.is_(True),
            )
        )
        if location is None:
            raise HTTPException(
                status_code=422, detail="A document location is inactive or outside this shop."
            )
        unit_price = line.unit_price
        if unit_price is None:
            unit_price = (
                product.sale_price if is_outgoing else product.purchase_price
            )
        if unit_price is None:
            side = "sale" if is_outgoing else "purchase"
            raise HTTPException(
                status_code=422,
                detail=f"Set a {side} price on the product or provide a line price.",
            )
        net_amount = _money(line.quantity * unit_price)
        subtotal += net_amount
        raw_lines.append((line, product, unit_price, net_amount))

    subtotal = _money(subtotal)
    discount_percent = payload.discount_percent
    discount_amount = _money(subtotal * discount_percent / Decimal("100"))
    remaining_discount = discount_amount
    remaining_subtotal = subtotal
    prepared_lines: list[BusinessDocumentLine] = []
    tax_total = ZERO
    document_total = ZERO
    for index, (line, product, unit_price, net_amount) in enumerate(raw_lines):
        if index == len(raw_lines) - 1:
            line_discount = remaining_discount
        elif remaining_subtotal == ZERO:
            line_discount = ZERO
        else:
            line_discount = _money(discount_amount * net_amount / subtotal) if subtotal else ZERO
            line_discount = min(line_discount, remaining_discount)
        remaining_discount -= line_discount
        remaining_subtotal -= net_amount
        taxable_amount = max(ZERO, net_amount - line_discount)
        tax_amount = (
            _money(taxable_amount * line.tax_rate / Decimal("100"))
            if payload.tax_mode == "assujetti"
            else ZERO
        )
        total_amount = taxable_amount + tax_amount
        prepared_lines.append(
            BusinessDocumentLine(
                id=uuid4(),
                organization_id=user.organization_id,
                shop_id=document.shop_id,
                document_id=document.id,
                line_number=index + 1,
                product_id=product.id,
                product_reference=product.internal_reference,
                product_designation=product.designation,
                unit_id=product.unit_id,
                quantity=line.quantity,
                unit_price=unit_price,
                tax_rate=line.tax_rate if payload.tax_mode == "assujetti" else ZERO,
                source_location_id=line.source_location_id,
                destination_location_id=line.destination_location_id,
                net_amount=net_amount,
                discount_amount=line_discount,
                taxable_amount=taxable_amount,
                tax_amount=tax_amount,
                total_amount=total_amount,
            )
        )
        tax_total += tax_amount
        document_total += total_amount
    session.add_all(prepared_lines)

    document.third_party_id = payload.third_party_id
    document.currency = payload.currency
    document.tax_regime = payload.tax_regime.strip() if payload.tax_regime else None
    document.tax_mode = payload.tax_mode
    document.settlement_method = payload.settlement_method
    document.reference_number = (
        payload.reference_number.strip() if payload.reference_number else None
    )
    document.document_date = payload.document_date or datetime.now(UTC)
    document.discount_percent = discount_percent
    document.subtotal = subtotal
    document.discount_amount = discount_amount
    document.tax_amount = _money(tax_total)
    document.stamp_amount = payload.stamp_amount
    document.total_amount = _money(document_total + payload.stamp_amount)
    return prepared_lines


def _allocate_document_number(document: BusinessDocument, session: Session) -> str:
    year = document.document_date.astimezone(UTC).year
    values = {
        "organization_id": document.organization_id,
        "shop_id": document.shop_id,
        "document_type": document.document_type,
        "calendar_year": year,
        "next_number": 2,
    }
    dialect = session.get_bind().dialect.name
    if dialect == "postgresql":
        insert_statement = pg_insert(DocumentSequence).values(**values)
    elif dialect == "sqlite":
        insert_statement = sqlite_insert(DocumentSequence).values(**values)
    else:
        raise RuntimeError(f"Unsupported database dialect for document numbering: {dialect}")
    statement = insert_statement.on_conflict_do_update(
        index_elements=[
            DocumentSequence.organization_id,
            DocumentSequence.shop_id,
            DocumentSequence.document_type,
            DocumentSequence.calendar_year,
        ],
        set_={"next_number": DocumentSequence.next_number + 1},
    ).returning(DocumentSequence.next_number)
    next_number = session.scalar(statement)
    issued_number = 1 if next_number == 2 else next_number - 1
    prefix = {"sale": "VTE", "purchase": "ACH", "quote": "DEV"}[document.document_type]
    return f"{prefix}-{year}-{issued_number:06d}"


def _post_document_stock(
    document: BusinessDocument,
    lines: list[BusinessDocumentLine],
    user: User,
    session: Session,
    *,
    reverse: bool = False,
) -> InventoryTransaction | None:
    if document.document_type == "quote":
        return None

    effects: dict[tuple[UUID, UUID], Decimal] = {}
    line_locations: list[tuple[BusinessDocumentLine, UUID | None, UUID | None]] = []
    for line in lines:
        if document.document_type == "sale":
            source = line.source_location_id
            destination = None
            delta = -line.quantity
        else:
            source = None
            destination = line.destination_location_id
            delta = line.quantity
        if reverse:
            source, destination = destination, source
            delta = -delta
        location_id = source or destination
        if location_id is None:
            raise HTTPException(status_code=409, detail="Document line has no stock location.")
        effects[(line.product_id, location_id)] = (
            effects.get((line.product_id, location_id), ZERO) + delta
        )
        line_locations.append((line, source, destination))

    for product_id, location_id in sorted(effects, key=lambda key: (str(key[0]), str(key[1]))):
        product = session.scalar(
            select(Product)
            .where(
                Product.id == product_id,
                Product.organization_id == user.organization_id,
                Product.is_active.is_(True),
            )
            .with_for_update()
        )
        location = session.scalar(
            select(StorageLocation)
            .where(
                StorageLocation.id == location_id,
                StorageLocation.organization_id == user.organization_id,
                StorageLocation.shop_id == document.shop_id,
                StorageLocation.is_active.is_(True),
            )
            .with_for_update()
        )
        if product is None or location is None:
            raise HTTPException(
                status_code=409, detail="A product or location is no longer active."
            )
        balance = session.scalar(
            select(StockBalance)
            .where(
                StockBalance.shop_id == document.shop_id,
                StockBalance.product_id == product_id,
                StockBalance.storage_location_id == location_id,
            )
            .with_for_update()
        )
        if effects[(product_id, location_id)] < 0 and (
            balance is None or balance.quantity + effects[(product_id, location_id)] < 0
        ):
            raise HTTPException(
                status_code=409,
                detail=f"Insufficient stock for {product.internal_reference}.",
            )

    transaction = InventoryTransaction(
        id=uuid4(),
        organization_id=user.organization_id,
        shop_id=document.shop_id,
        transaction_type="reversal"
        if reverse
        else ("issue" if document.document_type == "sale" else "receipt"),
        status="posted",
        reference_number=(
            f"REV-{document.document_number}" if reverse else document.document_number
        ),
        reason=f"Document {document.document_number}" + (" reversal" if reverse else " validation"),
        created_by=user.id,
        posted_by=user.id,
        transaction_date=datetime.now(UTC),
        posted_at=datetime.now(UTC),
        reversal_of_transaction_id=document.inventory_transaction_id if reverse else None,
    )
    session.add(transaction)
    for index, (line, source, destination) in enumerate(line_locations, start=1):
        session.add(
            InventoryTransactionLine(
                id=uuid4(),
                organization_id=user.organization_id,
                shop_id=document.shop_id,
                transaction_id=transaction.id,
                line_number=index,
                product_id=line.product_id,
                source_location_id=source,
                destination_location_id=destination,
                quantity=line.quantity,
                unit_id=line.unit_id,
                notes=f"Document {document.document_number}",
            )
        )
    for (product_id, location_id), delta in effects.items():
        if not upsert_stock_balance_delta(
            session,
            {
                "organization_id": user.organization_id,
                "shop_id": document.shop_id,
                "product_id": product_id,
                "storage_location_id": location_id,
                "quantity": delta,
                "updated_at": datetime.now(UTC),
            },
        ):
            raise HTTPException(status_code=409, detail="Stock changed; retry the operation.")
    return transaction


@commerce_router.get("/parties", response_model=list[ThirdPartyRead])
def list_parties(
    shop_id: UUID,
    search: str | None = Query(default=None, max_length=200),
    party_type: str | None = Query(default=None, pattern="^(customer|supplier|both)$"),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "commerce.parties.read", session)
    query = select(ThirdParty).where(
        ThirdParty.organization_id == user.organization_id,
        ThirdParty.is_active.is_(True),
    )
    if party_type:
        query = query.where(ThirdParty.party_type.in_((party_type, "both")))
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            (ThirdParty.display_name.ilike(term))
            | (ThirdParty.tax_identifier.ilike(term))
            | (ThirdParty.phone.ilike(term))
        )
    return list(session.scalars(query.order_by(ThirdParty.display_name).limit(500)))


@commerce_router.post("/parties", response_model=ThirdPartyRead, status_code=201)
def create_party(
    payload: ThirdPartyCreate,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "commerce.parties.write", session)
    _get_shop(shop_id, user, session)
    party = ThirdParty(
        id=uuid4(),
        organization_id=user.organization_id,
        **payload.model_dump(),
    )
    session.add(party)
    _audit(session, user, shop_id, "commerce.party.created", "third_party", party.id)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Party conflicts with existing data.") from None
    return party


@commerce_router.patch("/parties/{party_id}", response_model=ThirdPartyRead)
def update_party(
    party_id: UUID,
    payload: ThirdPartyUpdate,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "commerce.parties.write", session)
    party = session.scalar(
        select(ThirdParty).where(
            ThirdParty.id == party_id,
            ThirdParty.organization_id == user.organization_id,
        )
    )
    if party is None:
        raise HTTPException(status_code=404, detail="Party not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(party, field, value.strip() if isinstance(value, str) else value)
    _audit(session, user, shop_id, "commerce.party.updated", "third_party", party.id)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Party conflicts with existing data.") from None
    return party


@commerce_router.post("/documents", response_model=BusinessDocumentRead, status_code=201)
def create_document(
    payload: BusinessDocumentCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, payload.shop_id, "commerce.documents.write", session)
    _get_shop(payload.shop_id, user, session)
    _validate_party_for_document(payload.third_party_id, payload.document_type, user, session)
    document = BusinessDocument(
        id=uuid4(),
        organization_id=user.organization_id,
        shop_id=payload.shop_id,
        document_type=payload.document_type,
        status="draft",
        tax_mode=payload.tax_mode,
        settlement_method=payload.settlement_method,
        created_by=user.id,
        document_date=payload.document_date or datetime.now(UTC),
    )
    session.add(document)
    session.flush()
    _replace_document_lines(document, payload, user, session)
    _audit(
        session,
        user,
        document.shop_id,
        "commerce.document.created",
        "business_document",
        document.id,
        {"document_type": document.document_type},
    )
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        logger.exception("Could not save draft document.")
        raise HTTPException(
            status_code=409, detail="Document conflicts with existing data."
        ) from error
    session.refresh(document)
    return _document_read(document, session)


@commerce_router.get("/documents", response_model=list[BusinessDocumentRead])
def list_documents(
    shop_id: UUID,
    document_type: str | None = Query(default=None, pattern="^(sale|purchase|quote)$"),
    document_status: str | None = Query(
        default=None, alias="status", pattern="^(draft|validated|cancelled)$"
    ),
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "commerce.documents.read", session)
    query = select(BusinessDocument).where(
        BusinessDocument.organization_id == user.organization_id,
        BusinessDocument.shop_id == shop_id,
    )
    if document_type:
        query = query.where(BusinessDocument.document_type == document_type)
    if document_status:
        query = query.where(BusinessDocument.status == document_status)
    documents = session.scalars(query.order_by(BusinessDocument.document_date.desc()).limit(limit))
    return [_document_read(document, session) for document in documents]


@commerce_router.get("/documents/{document_id}", response_model=BusinessDocumentRead)
def get_document(
    document_id: UUID,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "commerce.documents.read", session)
    return _document_read(_document_or_404(document_id, shop_id, user, session), session)


@commerce_router.put("/documents/{document_id}", response_model=BusinessDocumentRead)
def update_document(
    document_id: UUID,
    payload: BusinessDocumentCreate,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, payload.shop_id, "commerce.documents.write", session)
    document = _document_or_404(document_id, payload.shop_id, user, session)
    if document.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft documents can be edited.")
    _replace_document_lines(document, payload, user, session)
    _audit(
        session,
        user,
        document.shop_id,
        "commerce.document.updated",
        "business_document",
        document.id,
    )
    session.commit()
    session.refresh(document)
    return _document_read(document, session)


@commerce_router.post("/documents/{document_id}/validate", response_model=BusinessDocumentRead)
def validate_document(
    document_id: UUID,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "commerce.documents.write", session)
    document = _document_or_404(document_id, shop_id, user, session)
    if document.status != "draft":
        raise HTTPException(status_code=409, detail="Only draft documents can be validated.")
    lines = list(
        session.scalars(
            select(BusinessDocumentLine)
            .where(BusinessDocumentLine.document_id == document.id)
            .order_by(BusinessDocumentLine.line_number)
            .with_for_update()
        )
    )
    if not lines:
        raise HTTPException(status_code=422, detail="A document must contain at least one line.")
    try:
        if document.document_type in ("sale", "quote"):
            _validate_minimum_profit(lines, user, session, document.tax_mode)
        document.document_number = _allocate_document_number(document, session)
        document.validated_at = datetime.now(UTC)
        document.validated_by = user.id
        document.status = "validated"
        transaction = _post_document_stock(document, lines, user, session)
        document.inventory_transaction_id = transaction.id if transaction else None
        if document.document_type == "sale" and document.settlement_method is not None:
            payment = Payment(
                id=uuid4(),
                organization_id=document.organization_id,
                shop_id=document.shop_id,
                document_id=document.id,
                amount=document.total_amount,
                payment_method=document.settlement_method,
                payment_date=datetime.now(UTC),
                status="posted",
                created_by=user.id,
            )
            session.add(payment)
            _audit(
                session,
                user,
                shop_id,
                "commerce.payment.created",
                "payment",
                payment.id,
                {
                    "document_id": str(document.id),
                    "amount": str(payment.amount),
                    "source": "document_validation",
                },
            )
        _audit(
            session,
            user,
            shop_id,
            "commerce.document.validated",
            "business_document",
            document.id,
            {"document_number": document.document_number, "total": str(document.total_amount)},
        )
        session.commit()
    except HTTPException:
        session.rollback()
        raise
    except IntegrityError as error:
        session.rollback()
        logger.exception("Document validation hit an integrity constraint.")
        raise HTTPException(
            status_code=409, detail="Document number conflicts; retry validation."
        ) from error
    session.refresh(document)
    return _document_read(document, session)


@commerce_router.post("/documents/{document_id}/cancel", response_model=BusinessDocumentRead)
def cancel_document(
    document_id: UUID,
    shop_id: UUID,
    reason: str = Query(min_length=3, max_length=500),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "commerce.documents.write", session)
    document = _document_or_404(document_id, shop_id, user, session)
    if document.status != "validated":
        raise HTTPException(status_code=409, detail="Only validated documents can be cancelled.")
    reason = reason.strip()
    if len(reason) < 3:
        raise HTTPException(status_code=422, detail="A clear cancellation reason is required.")
    paid = _paid_amount(document, session)
    if paid:
        raise HTTPException(
            status_code=409,
            detail="Reverse all document payments before cancelling the document.",
        )
    lines = list(
        session.scalars(
            select(BusinessDocumentLine)
            .where(BusinessDocumentLine.document_id == document.id)
            .order_by(BusinessDocumentLine.line_number)
            .with_for_update()
        )
    )
    try:
        reversal = _post_document_stock(document, lines, user, session, reverse=True)
        document.reversal_transaction_id = reversal.id if reversal else None
        document.status = "cancelled"
        document.cancelled_at = datetime.now(UTC)
        document.cancelled_by = user.id
        document.cancellation_reason = reason
        _audit(
            session,
            user,
            shop_id,
            "commerce.document.cancelled",
            "business_document",
            document.id,
            {"reason": reason},
        )
        session.commit()
    except HTTPException:
        session.rollback()
        raise
    except IntegrityError as error:
        session.rollback()
        logger.exception("Document cancellation hit an integrity constraint.")
        raise HTTPException(status_code=409, detail="Could not cancel this document.") from error
    session.refresh(document)
    return _document_read(document, session)


@commerce_router.get("/documents/{document_id}/payments", response_model=list[PaymentRead])
def list_document_payments(
    document_id: UUID,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "commerce.documents.read", session)
    document = _document_or_404(document_id, shop_id, user, session)
    return list(
        session.scalars(
            select(Payment)
            .where(Payment.document_id == document.id)
            .order_by(Payment.payment_date, Payment.created_at)
        )
    )


@commerce_router.post(
    "/documents/{document_id}/payments", response_model=PaymentRead, status_code=201
)
def create_document_payment(
    document_id: UUID,
    payload: PaymentCreate,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "commerce.payments.write", session)
    document = _document_or_404(document_id, shop_id, user, session)
    if document.status != "validated":
        raise HTTPException(status_code=409, detail="Payments require a validated document.")
    if document.document_type == "quote":
        raise HTTPException(status_code=409, detail="Quotes cannot receive payments.")
    document = session.scalar(
        select(BusinessDocument).where(BusinessDocument.id == document_id).with_for_update()
    )
    outstanding = document.total_amount - _paid_amount(document, session)
    if payload.amount > outstanding:
        raise HTTPException(status_code=422, detail="Payment exceeds the outstanding amount.")
    payment = Payment(
        id=uuid4(),
        organization_id=user.organization_id,
        shop_id=shop_id,
        document_id=document.id,
        amount=payload.amount,
        payment_method=payload.payment_method,
        reference_number=payload.reference_number.strip() if payload.reference_number else None,
        payment_date=payload.payment_date or datetime.now(UTC),
        status="posted",
        created_by=user.id,
    )
    session.add(payment)
    _audit(
        session,
        user,
        shop_id,
        "commerce.payment.created",
        "payment",
        payment.id,
        {"document_id": str(document.id), "amount": str(payment.amount)},
    )
    session.commit()
    return payment


@commerce_router.post("/payments/{payment_id}/reverse", response_model=PaymentRead)
def reverse_payment(
    payment_id: UUID,
    shop_id: UUID,
    payload: PaymentReverse,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "commerce.payments.write", session)
    payment = session.scalar(
        select(Payment)
        .where(
            Payment.id == payment_id,
            Payment.organization_id == user.organization_id,
            Payment.shop_id == shop_id,
        )
        .with_for_update()
    )
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found.")
    if payment.status != "posted":
        raise HTTPException(status_code=409, detail="Only posted payments can be reversed.")
    payment.status = "reversed"
    payment.reversed_by = user.id
    payment.reversed_at = datetime.now(UTC)
    payment.reversal_reason = payload.reason
    _audit(
        session,
        user,
        shop_id,
        "commerce.payment.reversed",
        "payment",
        payment.id,
        {"reason": payload.reason},
    )
    session.commit()
    return payment
