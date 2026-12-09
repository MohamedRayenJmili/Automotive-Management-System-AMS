import os

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.models import Base


def test_model_metadata_defines_ams_schemas():
    schema_names = {table.schema for table in Base.metadata.tables.values()}
    assert {"core", "catalog", "inventory", "system"} <= schema_names


def test_v1_tables_exist_in_postgresql():
    database_url = os.getenv("AMS_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("AMS_TEST_DATABASE_URL is not configured")

    from sqlalchemy import create_engine

    engine = create_engine(database_url)
    expected = {
        ("core", "organizations"),
        ("core", "shops"),
        ("core", "users"),
        ("catalog", "products"),
        ("catalog", "product_identifiers"),
        ("catalog", "catalog_import_jobs"),
        ("inventory", "storage_locations"),
        ("inventory", "stock_balances"),
        ("inventory", "inventory_transactions"),
        ("inventory", "inventory_transaction_lines"),
        ("inventory", "stocktaking_sessions"),
        ("inventory", "stocktaking_items"),
        ("system", "audit_logs"),
        ("commerce", "third_parties"),
        ("commerce", "business_documents"),
        ("commerce", "business_document_lines"),
        ("commerce", "document_sequences"),
        ("commerce", "payments"),
    }
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                """
                SELECT table_schema, table_name
                FROM information_schema.tables
                WHERE table_type = 'BASE TABLE'
                """
            )
        )
        actual = set(rows)
        stock_checks = connection.execute(
            text(
                """
                SELECT pg_get_constraintdef(constraint_row.oid)
                FROM pg_constraint AS constraint_row
                JOIN pg_class AS relation ON relation.oid = constraint_row.conrelid
                JOIN pg_namespace AS namespace ON namespace.oid = constraint_row.connamespace
                WHERE namespace.nspname = 'inventory'
                  AND relation.relname = 'stock_balances'
                  AND constraint_row.contype = 'c'
                  AND pg_get_constraintdef(constraint_row.oid) LIKE '%quantity >=%'
                """
            )
        ).fetchall()
        price_check = connection.execute(
            text(
                """
                SELECT count(*)
                FROM pg_constraint
                WHERE conname = 'ck_products_nonnegative_prices'
                  AND contype = 'c'
                """
            )
        ).scalar_one()
        phase4_permissions = connection.execute(
            text(
                """
                SELECT count(*)
                FROM core.permissions
                WHERE code IN (
                    'catalog.brand.write', 'catalog.category.write', 'catalog.identifier.write',
                    'catalog.import.write', 'commerce.parties.read', 'commerce.parties.write',
                    'commerce.documents.read', 'commerce.documents.write',
                    'commerce.payments.write', 'inventory.stocktaking.read',
                    'inventory.stocktaking.write', 'system.audit.read'
                )
                """
            )
        ).scalar_one()
    assert expected <= actual
    assert stock_checks
    assert price_check == 1
    assert phase4_permissions == 12


def test_database_url_is_postgresql():
    url = make_url(os.getenv("AMS_TEST_DATABASE_URL", "postgresql+psycopg://ams:ams@127.0.0.1/ams"))
    assert url.get_backend_name() == "postgresql"
