import csv
import io
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID, uuid4
from zipfile import BadZipFile

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_shop_permission
from app.api.schemas import ImportJobRead, ImportPreviewRead, ImportPreviewRow
from app.core.database import get_db
from app.models import (
    AuditLog,
    Brand,
    CatalogImportJob,
    Category,
    Product,
    Unit,
    User,
)

import_router = APIRouter()
MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_ROWS = 5000
SUPPORTED_COLUMNS = {
    "internal_reference",
    "designation",
    "unit_code",
    "brand",
    "category",
    "minimum_stock",
    "purchase_price",
    "sale_price",
    "notes",
}


async def _read_upload(upload: UploadFile) -> tuple[str, bytes]:
    filename = Path(upload.filename or "").name.strip()
    suffix = Path(filename).suffix.lower()
    if suffix not in (".csv", ".xlsx"):
        raise HTTPException(status_code=415, detail="Upload a .csv or .xlsx product file.")
    content = await upload.read(MAX_IMPORT_BYTES + 1)
    if not content:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="Import files must not exceed 5 MB.")
    return filename[:255] or f"catalog{suffix}", content


def _read_rows(filename: str, content: bytes) -> list[dict[str, str]]:
    suffix = Path(filename).suffix.lower()
    try:
        if suffix == ".csv":
            text = content.decode("utf-8-sig")
            return [
                {
                    str(key or "").strip().lower(): str(value or "").strip()
                    for key, value in row.items()
                }
                for row in csv.DictReader(io.StringIO(text))
            ]

        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        try:
            worksheet = workbook.active
            row_iterator = worksheet.iter_rows(values_only=True)
            headers = next(row_iterator, None)
            if not headers:
                return []
            normalized_headers = [str(value or "").strip().lower() for value in headers]
            rows = []
            for values in row_iterator:
                rows.append(
                    {
                        header: str(value or "").strip()
                        for header, value in zip(normalized_headers, values, strict=False)
                    }
                )
            return rows
        finally:
            workbook.close()
    except (
        BadZipFile,
        InvalidFileException,
        UnicodeDecodeError,
        csv.Error,
        OSError,
        ValueError,
    ) as error:
        raise HTTPException(
            status_code=422, detail=f"Could not read the import file: {error}"
        ) from error


def _optional_decimal(value: str, column: str, errors: list[str]) -> Decimal | None:
    if not value:
        return None
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        errors.append(f"{column} must be a decimal number using a dot separator.")
        return None
    if not parsed.is_finite() or parsed < 0 or parsed.as_tuple().exponent < -3:
        errors.append(f"{column} must be non-negative with at most 3 decimal places.")
        return None
    return parsed


def _preview(
    filename: str,
    content: bytes,
    organization_id: UUID,
    session: Session,
) -> ImportPreviewRead:
    raw_rows = _read_rows(filename, content)
    if len(raw_rows) > MAX_IMPORT_ROWS:
        raise HTTPException(
            status_code=413, detail=f"Imports are limited to {MAX_IMPORT_ROWS} rows."
        )
    if not raw_rows:
        raise HTTPException(status_code=422, detail="The file contains no product rows.")

    provided_columns = set(raw_rows[0])
    required = {"internal_reference", "designation"}
    missing = required - provided_columns
    if missing:
        missing_list = ", ".join(sorted(missing))
        raise HTTPException(
            status_code=422, detail=f"Required columns are missing: {missing_list}."
        )
    unknown_columns = provided_columns - SUPPORTED_COLUMNS
    if unknown_columns:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported columns: {', '.join(sorted(unknown_columns))}.",
        )

    units = {
        unit.code.lower(): unit
        for unit in session.scalars(select(Unit).where(Unit.is_active.is_(True)))
    }
    product_references = {
        reference.lower()
        for reference in session.scalars(
            select(Product.internal_reference).where(Product.organization_id == organization_id)
        )
    }
    seen_references: set[str] = set()
    rows = []
    for row_number, raw in enumerate(raw_rows, start=2):
        errors: list[str] = []
        reference = raw.get("internal_reference", "").strip()
        designation = raw.get("designation", "").strip()
        unit_code = raw.get("unit_code", "piece").strip().lower() or "piece"
        brand = raw.get("brand", "").strip() or None
        category = raw.get("category", "").strip() or None
        if not reference:
            errors.append("internal_reference is required.")
        if not designation:
            errors.append("designation is required.")
        if unit_code not in units:
            errors.append(f"Unknown unit_code '{unit_code}'.")
        normalized_reference = reference.casefold()
        if normalized_reference in product_references:
            errors.append(f"Reference '{reference}' already exists.")
        if normalized_reference in seen_references:
            errors.append(f"Reference '{reference}' is duplicated in this file.")
        seen_references.add(normalized_reference)
        rows.append(
            ImportPreviewRow(
                row_number=row_number,
                internal_reference=reference,
                designation=designation,
                unit_code=unit_code,
                brand=brand,
                category=category,
                minimum_stock=_optional_decimal(
                    raw.get("minimum_stock", ""), "minimum_stock", errors
                ),
                purchase_price=_optional_decimal(
                    raw.get("purchase_price", ""), "purchase_price", errors
                ),
                sale_price=_optional_decimal(raw.get("sale_price", ""), "sale_price", errors),
                notes=raw.get("notes", "").strip() or None,
                errors=errors,
            )
        )
    valid_count = sum(not row.errors for row in rows)
    error_count = sum(bool(row.errors) for row in rows)
    return ImportPreviewRead(
        filename=filename,
        row_count=len(rows),
        valid_count=valid_count,
        error_count=error_count,
        rows=rows,
    )


@import_router.post("/catalog/imports/preview", response_model=ImportPreviewRead)
async def preview_product_import(
    shop_id: UUID,
    upload: UploadFile = File(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.import.write", session)
    filename, content = await _read_upload(upload)
    return _preview(filename, content, user.organization_id, session)


@import_router.post("/catalog/imports", response_model=ImportJobRead, status_code=201)
async def import_products(
    shop_id: UUID,
    upload: UploadFile = File(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.import.write", session)
    filename, content = await _read_upload(upload)
    preview = _preview(filename, content, user.organization_id, session)
    if preview.error_count:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "Import was not applied; correct all preview errors first.",
                "preview": preview.model_dump(mode="json"),
            },
        )

    brand_map = {
        brand.name.casefold(): brand
        for brand in session.scalars(
            select(Brand).where(Brand.organization_id == user.organization_id)
        )
    }
    category_map = {
        category.name.casefold(): category
        for category in session.scalars(
            select(Category).where(Category.organization_id == user.organization_id)
        )
    }
    unit_map = {
        unit.code.casefold(): unit
        for unit in session.scalars(select(Unit).where(Unit.is_active.is_(True)))
    }
    job = CatalogImportJob(
        id=uuid4(),
        organization_id=user.organization_id,
        shop_id=shop_id,
        source_filename=filename,
        import_type="products",
        status="completed",
        row_count=preview.row_count,
        imported_count=preview.valid_count,
        error_count=0,
        created_by=user.id,
    )
    session.add(job)
    for row in preview.rows:
        brand = None
        if row.brand:
            brand = brand_map.get(row.brand.casefold())
            if brand is None:
                brand = Brand(id=uuid4(), organization_id=user.organization_id, name=row.brand)
                session.add(brand)
                brand_map[row.brand.casefold()] = brand
        category = None
        if row.category:
            category = category_map.get(row.category.casefold())
            if category is None:
                category = Category(
                    id=uuid4(), organization_id=user.organization_id, name=row.category
                )
                session.add(category)
                category_map[row.category.casefold()] = category
        session.add(
            Product(
                id=uuid4(),
                organization_id=user.organization_id,
                internal_reference=row.internal_reference,
                designation=row.designation,
                unit_id=unit_map[row.unit_code].id,
                brand_id=brand.id if brand else None,
                category_id=category.id if category else None,
                minimum_stock=row.minimum_stock,
                purchase_price=row.purchase_price,
                sale_price=row.sale_price,
                notes=row.notes,
            )
        )
    session.add(
        AuditLog(
            id=uuid4(),
            organization_id=user.organization_id,
            shop_id=shop_id,
            user_id=user.id,
            action="catalog.products.imported",
            entity_type="catalog_import_job",
            entity_id=job.id,
            details={"rows": job.row_count, "imported": job.imported_count},
        )
    )
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="Catalog changed during import; preview the file again."
        ) from error
    session.refresh(job)
    return job


@import_router.get("/catalog/imports", response_model=list[ImportJobRead])
def list_import_jobs(
    shop_id: UUID,
    limit: int = 100,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    require_shop_permission(user, shop_id, "catalog.import.write", session)
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=422, detail="Limit must be between 1 and 500.")
    return list(
        session.scalars(
            select(CatalogImportJob)
            .where(
                CatalogImportJob.organization_id == user.organization_id,
                CatalogImportJob.shop_id == shop_id,
            )
            .order_by(CatalogImportJob.created_at.desc())
            .limit(limit)
        )
    )
