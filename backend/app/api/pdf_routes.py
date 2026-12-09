from decimal import Decimal
from html import escape
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_shop_permission
from app.core.database import get_db
from app.models import (
    AuditLog,
    BusinessDocument,
    BusinessDocumentLine,
    Organization,
    Payment,
    Shop,
    ThirdParty,
    User,
)

pdf_router = APIRouter()
PDF_EXPORT_ACTION = "commerce.document.pdf_exported"


def _format_amount(value: Decimal) -> str:
    return f"{value:.3f}".replace(".", ",")


def _document_html(
    document: BusinessDocument,
    lines: list[BusinessDocumentLine],
    party: ThirdParty | None,
    organization: Organization,
    shop: Shop,
    payments: list[Payment],
    created_by_name: str,
    *,
    duplicate: bool,
) -> str:
    is_assujetti = document.tax_mode == "assujetti"
    if is_assujetti:
        item_headers = (
            "<th>Réf</th><th>Désignation</th><th>Qté</th><th>PU HT</th>"
            "<th>TVA</th><th>Total TTC</th>"
        )
        item_rows = (
            "<tr>"
            f"<td>{escape(line.product_reference)}</td>"
            f"<td>{escape(line.product_designation)}</td>"
            f"<td class=\"number\">{line.quantity:.3f}</td>"
            f"<td class=\"number\">{_format_amount(line.unit_price)}</td>"
            f"<td class=\"number\">{line.tax_rate:.2f}%</td>"
            f"<td class=\"number\">{_format_amount(line.total_amount)}</td>"
            "</tr>"
            for line in lines
        )
    else:
        item_headers = (
            "<th>Réf</th><th>Désignation</th><th>Qté</th>"
            "<th>PU TTC</th><th>Total TTC</th>"
        )
        item_rows = (
            "<tr>"
            f"<td>{escape(line.product_reference)}</td>"
            f"<td>{escape(line.product_designation)}</td>"
            f"<td class=\"number\">{line.quantity:.3f}</td>"
            f"<td class=\"number\">{_format_amount(line.unit_price)}</td>"
            f"<td class=\"number\">{_format_amount(line.total_amount)}</td>"
            "</tr>"
            for line in lines
        )
    rows = "".join(item_rows)
    titles = {"sale": "FACTURE", "purchase": "BON D'ACHAT", "quote": "DEVIS"}
    title = titles[document.document_type]
    client_name = party.display_name if party else "Client de passage"
    seller_name = organization.legal_name or organization.name
    seller_lines = [
        seller_name,
        shop.name,
        organization.address or shop.address,
        organization.phone or shop.phone,
        organization.email,
        f"Matricule fiscal : {organization.tax_identifier}"
        if organization.tax_identifier
        else None,
        f"Registre de commerce : {organization.registration_number}"
        if organization.registration_number
        else None,
    ]
    seller_html = "<br>".join(escape(value) for value in seller_lines if value)
    party_lines = [
        party.legal_name if party else None,
        party.address if party else None,
        party.phone if party else None,
        party.email if party else None,
        f"Matricule fiscal : {party.tax_identifier}"
        if party and party.tax_identifier
        else None,
    ]
    party_html = "<br>".join(escape(value) for value in party_lines if value)
    payment_labels = {
        "cash": "Espèces",
        "card": "Carte",
        "bank_transfer": "Virement",
        "cheque": "Chèque",
        "other": "Autre",
    }
    payment_text = " · ".join(
        f"{payment_labels.get(payment.payment_method, payment.payment_method)} "
        f"{_format_amount(payment.amount)} {escape(document.currency)}"
        for payment in payments
    ) or ("Aucun paiement à ce stade" if document.document_type == "quote" else "Non réglé")
    payment_heading = (
        "Informations devis" if document.document_type == "quote" else "Mode de règlement"
    )
    payment_note = (
        "Devis sans effet sur le stock"
        if document.document_type == "quote"
        else f"Statut : {escape(document.status)}"
    )
    notice = (
        "Arrêtée la présente facture à la somme indiquée ci-dessus."
        if document.document_type == "sale"
        else "Document généré par AMS. Vérifiez les informations avant émission."
    )
    watermark = '<div class="watermark">DUPLICATA</div>' if duplicate else ""
    discount_line = ""
    if document.discount_amount:
        discount_line = (
            f"<tr><td>Remise ({document.discount_percent:.2f}%)</td>"
            f"<td class=\"number\">-{_format_amount(document.discount_amount)} "
            f"{escape(document.currency)}</td></tr>"
        )
    stamp_line = ""
    if document.stamp_amount:
        stamp_line = (
            f"<tr><td>Timbre fiscal</td>"
            f"<td class=\"number\">{_format_amount(document.stamp_amount)} "
            f"{escape(document.currency)}</td></tr>"
        )
    totals_rows = (
        f"<tr><td>Brut H.T.</td><td class=\"number\">{_format_amount(document.subtotal)} "
        f"{escape(document.currency)}</td></tr>{discount_line}"
        f"<tr><td>Total T.V.A.</td><td class=\"number\">{_format_amount(document.tax_amount)} "
        f"{escape(document.currency)}</td></tr>{stamp_line}"
        f"<tr><td>Total T.T.C.</td><td class=\"number\">{_format_amount(document.total_amount)} "
        f"{escape(document.currency)}</td></tr>"
        if is_assujetti
        else f"{discount_line}{stamp_line}"
        f"<tr><td>Total T.T.C.</td><td class=\"number\">{_format_amount(document.total_amount)} "
        f"{escape(document.currency)}</td></tr>"
    )
    return f"""<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <style>
    @page {{
      size: A4; margin: 11mm;
      @bottom-right {{ content: "Page " counter(page) " / " counter(pages); font: 8pt Arial; }}
    }}
    * {{ box-sizing: border-box; }}
    body {{ font: 9pt Arial, sans-serif; color: #202020; margin: 0; }}
    .watermark {{
      position: fixed; z-index: 0; top: 40%; left: 0; width: 100%;
      color: #c00; opacity: .13; text-align: center;
      font-size: 64pt; font-weight: bold; transform: rotate(-35deg);
    }}
    main {{ position: relative; z-index: 1; }}
    .header {{ display: flex; justify-content: space-between; gap: 12mm; min-height: 23mm; }}
    .seller {{ font-size: 8pt; line-height: 1.4; }}
    .seller strong {{ font-size: 12pt; }}
    .brand {{ text-align: right; font-weight: bold; color: #c99000; font-size: 15pt; }}
    .document-box {{ display: flex; gap: 2mm; margin: 8mm 0 9mm; }}
    .document-meta {{ width: 47%; }}
    h1 {{ font-size: 13pt; margin: 0 0 2mm; background: #e6e6e6; border: 1px solid #444;
          border-radius: 3mm; padding: 1mm 2mm; font-style: italic; }}
    .meta-table {{ border-collapse: collapse; width: 100%; font-size: 8pt; }}
    .meta-table th, .meta-table td {{ border: 1px solid #444; text-align: center; padding: 1mm; }}
    .customer {{ border: 1px solid #444; border-radius: 3mm; padding: 3mm; width: 53%;
                 min-height: 27mm; }}
    .customer strong {{ display: block; margin-bottom: 2mm; }}
    .details {{ font-size: 8pt; min-height: 5mm; text-align: right; margin-bottom: 5mm; }}
    table.items {{ width: 100%; border-collapse: collapse; table-layout: fixed; }}
    .items th, .items td {{ border: 1px solid #555; padding: 1.2mm; vertical-align: top; }}
    .items th {{ background: #e6e6e6; text-align: center; }}
    .items th:nth-child(1) {{ width: 17%; }}
    .items th:nth-child(2) {{ width: 38%; }}
    .items th:nth-child(3) {{ width: 8%; }}
    .items th:nth-child(4) {{ width: 14%; }}
    .items th:nth-child(5) {{ width: 9%; }}
    .items th:nth-child(6) {{ width: 14%; }}
    .number {{ text-align: right; white-space: nowrap; }}
    .lower {{ display: flex; gap: 3mm; margin-top: 3mm; align-items: flex-start; }}
    .payment {{ border: 1px solid #555; border-radius: 3mm; padding: 2mm; width: 59%;
                min-height: 25mm; font-size: 8pt; }}
    .totals {{ border-collapse: collapse; width: 41%; font-size: 8pt; }}
    .totals td {{ border-bottom: 1px solid #bbb; padding: 1mm; }}
    .totals tr:last-child {{ font-weight: bold; font-size: 10pt; }}
    .notice {{ margin-top: 4mm; font-size: 8pt; }}
    .signatures {{ display: flex; gap: 2mm; margin-top: 8mm; }}
    .signature {{ border: 1px solid #555; border-radius: 3mm; height: 23mm; width: 50%;
                  text-align: center; padding-top: 2mm; font-size: 8pt; }}
  </style>
</head>
<body>
  {watermark}
  <main>
    <header class="header">
      <div class="seller"><strong>{seller_html}</strong></div>
      <div class="brand">{escape(shop.name)}</div>
    </header>
    <section class="document-box">
      <div class="document-meta">
        <h1>{title} {escape(document.document_number or "")}</h1>
        <table class="meta-table">
          <tr><th>Date</th><th>Client</th></tr>
          <tr><td>{document.document_date:%d/%m/%Y}</td>
              <td>{escape(party.tax_identifier or "") if party else ""}</td></tr>
        </table>
      </div>
      <div class="customer"><strong>{escape(client_name)}</strong>{party_html}</div>
    </section>
    <div class="details">Saisi par : {escape(created_by_name)}</div>
    <table class="items">
      <thead><tr>{item_headers}</tr></thead>
      <tbody>{rows}</tbody>
    </table>
    <section class="lower">
      <div class="payment">
        <strong>{payment_heading}</strong><br>{payment_text}<br><br>
        {payment_note}
      </div>
      <table class="totals">
        {totals_rows}
      </table>
    </section>
    <p class="notice">{notice}</p>
    <section class="signatures">
      <div class="signature">Le Client</div>
      <div class="signature">Le Service Commercial</div>
    </section>
  </main>
</body>
</html>"""


@pdf_router.get("/documents/{document_id}/pdf")
def document_pdf(
    document_id: UUID,
    shop_id: UUID,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "commerce.documents.read", session)
    document = session.scalar(
        select(BusinessDocument)
        .where(
            BusinessDocument.id == document_id,
            BusinessDocument.organization_id == user.organization_id,
            BusinessDocument.shop_id == shop_id,
        )
        .with_for_update()
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if document.status == "draft" or not document.document_number:
        raise HTTPException(status_code=409, detail="Validate the document before exporting it.")

    lines = list(
        session.scalars(
            select(BusinessDocumentLine)
            .where(BusinessDocumentLine.document_id == document.id)
            .order_by(BusinessDocumentLine.line_number)
        )
    )
    organization = session.get(Organization, user.organization_id)
    shop = session.scalar(
        select(Shop).where(
            Shop.id == shop_id,
            Shop.organization_id == user.organization_id,
        )
    )
    if organization is None or shop is None:
        raise HTTPException(status_code=404, detail="Business profile not found.")
    party = None
    if document.third_party_id:
        party = session.scalar(
            select(ThirdParty).where(
                ThirdParty.id == document.third_party_id,
                ThirdParty.organization_id == user.organization_id,
            )
        )
    payments = list(
        session.scalars(
            select(Payment)
            .where(Payment.document_id == document.id, Payment.status == "posted")
            .order_by(Payment.payment_date, Payment.created_at)
        )
    )
    created_by_name = session.scalar(
        select(User.full_name).where(
            User.id == document.created_by,
            User.organization_id == user.organization_id,
        )
    ) or ""
    previous_exports = session.scalar(
        select(func.count(AuditLog.id)).where(
            AuditLog.organization_id == user.organization_id,
            AuditLog.shop_id == shop_id,
            AuditLog.entity_type == "business_document",
            AuditLog.entity_id == document.id,
            AuditLog.action == PDF_EXPORT_ACTION,
        )
    )
    duplicate = document.document_type == "sale" and previous_exports > 0

    try:
        from weasyprint import HTML

        pdf_data = HTML(
            string=_document_html(
                document,
                lines,
                party,
                organization,
                shop,
                payments,
                created_by_name,
                duplicate=duplicate,
            ),
            base_url=None,
        ).write_pdf()
    except (ImportError, OSError) as error:
        raise HTTPException(
            status_code=503,
            detail=(
                "PDF rendering is not installed or its native runtime is unavailable. "
                "Install the optional backend[pdf] extra."
            ),
        ) from error

    session.add(
        AuditLog(
            id=uuid4(),
            organization_id=user.organization_id,
            shop_id=shop_id,
            user_id=user.id,
            action=PDF_EXPORT_ACTION,
            entity_type="business_document",
            entity_id=document.id,
            details={"duplicate": duplicate, "document_number": document.document_number},
        )
    )
    session.commit()
    safe_number = "".join(
        char for char in document.document_number if char.isalnum() or char in "-_"
    )
    return Response(
        content=pdf_data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_number}.pdf"'},
    )
