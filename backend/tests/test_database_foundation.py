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
        ("inventory", "storage_locations"),
        ("inventory", "stock_balances"),
        ("inventory", "inventory_transactions"),
        ("inventory", "inventory_transaction_lines"),
        ("inventory", "stocktaking_sessions"),
        ("inventory", "stocktaking_items"),
        ("system", "audit_logs"),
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
                SELECT check_clause
                FROM information_schema.check_constraints
                WHERE constraint_schema = 'inventory'
                  AND check_clause LIKE '%quantity >= 0%'
                """
            )
        ).fetchall()
    assert expected <= actual
    assert stock_checks


def test_database_url_is_postgresql():
    url = make_url(os.getenv("AMS_TEST_DATABASE_URL", "postgresql+psycopg://ams:ams@127.0.0.1/ams"))
    assert url.get_backend_name() == "postgresql"
