import hashlib
import sqlite3
from pathlib import Path
from typing import Any

EXPECTED_TABLES = {
    "produits",
    "mouvements_stock",
    "achats",
    "achat_lignes",
    "clients",
    "fournisseurs",
    "paiements",
    "ventes",
    "vente_lignes",
}

PRODUCT_CHECKS = {
    "blank_reference_rows": "reference IS NULL OR trim(reference) = ''",
    "blank_designation_rows": "designation IS NULL OR trim(designation) = ''",
    "negative_stock_rows": "stock_actuel < 0",
    "negative_minimum_stock_rows": "stock_min < 0",
    "negative_price_rows": "prix_achat < 0 OR prix_vente < 0",
    "missing_brand_rows": "marque IS NULL OR trim(marque) = ''",
    "missing_category_rows": "categorie IS NULL OR trim(categorie) = ''",
    "missing_unit_rows": "unite IS NULL OR trim(unite) = ''",
}


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _count(connection: sqlite3.Connection, query: str) -> int:
    return int(connection.execute(query).fetchone()[0])


def inspect_sqlite_database(source: Path) -> dict[str, Any]:
    source = source.expanduser().resolve(strict=True)
    if not source.is_file():
        raise ValueError(f"SQLite source is not a regular file: {source}")

    digest = hashlib.sha256()
    with source.open("rb") as source_file:
        for chunk in iter(lambda: source_file.read(1024 * 1024), b""):
            digest.update(chunk)

    connection = sqlite3.connect(
        f"{source.as_uri()}?mode=ro&immutable=1",
        uri=True,
    )
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only = ON")
        table_rows = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()
        table_names = {row["name"] for row in table_rows}
        missing_tables = sorted(EXPECTED_TABLES - table_names)
        if missing_tables:
            raise ValueError(
                "The SQLite source does not match the inspected legacy schema; "
                f"missing tables: {', '.join(missing_tables)}"
            )

        tables: list[dict[str, Any]] = []
        foreign_key_violations = 0
        for table_name in sorted(table_names):
            quoted_table = _quote_identifier(table_name)
            columns = connection.execute(f"PRAGMA table_info({quoted_table})").fetchall()
            foreign_keys = connection.execute(f"PRAGMA foreign_key_list({quoted_table})").fetchall()
            tables.append(
                {
                    "name": table_name,
                    "row_count": _count(connection, f"SELECT count(*) FROM {quoted_table}"),
                    "columns": [
                        {
                            "name": column["name"],
                            "type": column["type"],
                            "not_null": bool(column["notnull"]),
                            "primary_key_position": column["pk"],
                        }
                        for column in columns
                    ],
                    "foreign_keys": [
                        {
                            "column": foreign_key["from"],
                            "referenced_table": foreign_key["table"],
                            "referenced_column": foreign_key["to"],
                            "on_delete": foreign_key["on_delete"],
                        }
                        for foreign_key in foreign_keys
                    ],
                }
            )
            foreign_key_violations += len(
                connection.execute(f"PRAGMA foreign_key_check({quoted_table})").fetchall()
            )

        product_checks = {
            name: _count(connection, f"SELECT count(*) FROM produits WHERE {condition}")
            for name, condition in PRODUCT_CHECKS.items()
        }
        product_checks["duplicate_normalized_references"] = _count(
            connection,
            """
            SELECT count(*) FROM (
                SELECT lower(trim(reference))
                FROM produits
                GROUP BY lower(trim(reference))
                HAVING lower(trim(reference)) = '' OR count(*) > 1
            )
            """,
        )
        movement_checks = {
            "rows_with_missing_product": _count(
                connection,
                """
                SELECT count(*)
                FROM mouvements_stock AS movement
                LEFT JOIN produits AS product ON product.id = movement.produit_id
                WHERE product.id IS NULL
                """,
            ),
            "rows_with_nonpositive_quantity": _count(
                connection,
                "SELECT count(*) FROM mouvements_stock WHERE quantite <= 0",
            ),
            "stock_chain_discontinuities": _count(
                connection,
                """
                SELECT count(*)
                FROM (
                    SELECT
                        stock_avant,
                        lag(stock_apres) OVER (
                            PARTITION BY produit_id ORDER BY created_at, id
                        ) AS prior_stock
                    FROM mouvements_stock
                )
                WHERE prior_stock IS NOT NULL AND stock_avant != prior_stock
                """,
            ),
            "latest_movement_stock_disagreements": _count(
                connection,
                """
                SELECT count(*)
                FROM produits AS product
                JOIN (
                    SELECT produit_id, stock_apres
                    FROM (
                        SELECT
                            produit_id,
                            stock_apres,
                            row_number() OVER (
                                PARTITION BY produit_id ORDER BY created_at DESC, id DESC
                            ) AS row_number
                        FROM mouvements_stock
                    )
                    WHERE row_number = 1
                ) AS latest ON latest.produit_id = product.id
                WHERE latest.stock_apres != product.stock_actuel
                """,
            ),
            "products_with_no_movement": _count(
                connection,
                """
                SELECT count(*)
                FROM produits AS product
                WHERE NOT EXISTS (
                    SELECT 1 FROM mouvements_stock AS movement
                    WHERE movement.produit_id = product.id
                )
                """,
            ),
        }
        checks = {
            "sqlite_integrity_check": connection.execute("PRAGMA integrity_check").fetchone()[0],
            "foreign_key_violations": foreign_key_violations,
            "products": product_checks,
            "inventory_movements": movement_checks,
            "inventory_totals": {
                "product_count": _count(connection, "SELECT count(*) FROM produits"),
                "current_stock_quantity_sum": connection.execute(
                    "SELECT coalesce(sum(stock_actuel), 0) FROM produits"
                ).fetchone()[0],
                "movement_count": _count(connection, "SELECT count(*) FROM mouvements_stock"),
                "movement_quantity_sum": connection.execute(
                    "SELECT coalesce(sum(quantite), 0) FROM mouvements_stock"
                ).fetchone()[0],
            },
            "distinct_product_values": {
                column: _count(
                    connection,
                    f"""
                    SELECT count(DISTINCT lower(trim({column})))
                    FROM produits
                    WHERE {column} IS NOT NULL AND trim({column}) <> ''
                    """,
                )
                for column in ("marque", "categorie", "unite")
            },
        }
        return {
            "source_file_name": source.name,
            "source_sha256": digest.hexdigest(),
            "source_size_bytes": source.stat().st_size,
            "sqlite_version": connection.execute("SELECT sqlite_version()").fetchone()[0],
            "tables": tables,
            "checks": checks,
            "migration_scope": {
                "inventory_tables": ["produits", "mouvements_stock"],
                "out_of_v1_scope_tables": [
                    name
                    for name in (
                        "achats",
                        "achat_lignes",
                        "clients",
                        "fournisseurs",
                        "paiements",
                        "ventes",
                        "vente_lignes",
                    )
                ],
            },
        }
    finally:
        connection.close()
