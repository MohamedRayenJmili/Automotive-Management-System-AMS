from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_shop_permission
from app.api.schemas import AuditLogRead, MonthlySummaryRead
from app.core.database import get_db
from app.models import AuditLog, BusinessDocument, Payment, User

reports_router = APIRouter()


@reports_router.get("/reports/monthly-summary", response_model=MonthlySummaryRead)
def monthly_summary(
    shop_id: UUID,
    year: int = Query(ge=2000, le=2200),
    month: int = Query(ge=1, le=12),
    currency: str = Query(default="TND", pattern="^[A-Za-z]{3}$"),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    """Return a management reconciliation, not an accountant-certified tax filing."""
    require_shop_permission(user, shop_id, "commerce.documents.read", session)
    currency = currency.upper()
    start = datetime(year, month, 1, tzinfo=UTC)
    end = datetime(year + (month == 12), 1 if month == 12 else month + 1, 1, tzinfo=UTC)

    def document_totals(document_type: str):
        row = session.execute(
            select(
                func.count(BusinessDocument.id),
                func.coalesce(func.sum(BusinessDocument.subtotal), 0),
                func.coalesce(func.sum(BusinessDocument.discount_amount), 0),
                func.coalesce(func.sum(BusinessDocument.tax_amount), 0),
                func.coalesce(func.sum(BusinessDocument.stamp_amount), 0),
                func.coalesce(func.sum(BusinessDocument.total_amount), 0),
            ).where(
                BusinessDocument.organization_id == user.organization_id,
                BusinessDocument.shop_id == shop_id,
                BusinessDocument.document_type == document_type,
                BusinessDocument.currency == currency,
                BusinessDocument.status == "validated",
                BusinessDocument.document_date >= start,
                BusinessDocument.document_date < end,
            )
        ).one()
        return row

    sale_count, sale_subtotal, sale_discount, sale_tax, sale_stamp, sale_total = document_totals(
        "sale"
    )
    (
        purchase_count,
        purchase_subtotal,
        _,
        purchase_tax,
        _,
        purchase_total,
    ) = document_totals("purchase")

    def payment_total(document_type: str) -> object:
        return session.scalar(
            select(func.coalesce(func.sum(Payment.amount), 0))
            .join(BusinessDocument, BusinessDocument.id == Payment.document_id)
            .where(
                Payment.organization_id == user.organization_id,
                Payment.shop_id == shop_id,
                Payment.status == "posted",
                Payment.payment_date >= start,
                Payment.payment_date < end,
                BusinessDocument.document_type == document_type,
                BusinessDocument.currency == currency,
            )
        )

    return MonthlySummaryRead(
        year=year,
        month=month,
        currency=currency,
        sales_document_count=sale_count,
        sales_subtotal=sale_subtotal,
        sales_discount=sale_discount,
        sales_tax=sale_tax,
        sales_stamp=sale_stamp,
        sales_total=sale_total,
        purchase_document_count=purchase_count,
        purchase_subtotal=purchase_subtotal,
        purchase_tax=purchase_tax,
        purchase_total=purchase_total,
        payments_received=payment_total("sale"),
        payments_made=payment_total("purchase"),
    )


@reports_router.get("/audit-logs", response_model=list[AuditLogRead])
def list_audit_logs(
    shop_id: UUID,
    entity_type: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=100, ge=1, le=500),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "system.audit.read", session)
    query = select(AuditLog).where(
        AuditLog.organization_id == user.organization_id,
        AuditLog.shop_id == shop_id,
    )
    if entity_type:
        query = query.where(AuditLog.entity_type == entity_type)
    return list(session.scalars(query.order_by(AuditLog.occurred_at.desc()).limit(limit)))
