import sqlite3
from pathlib import Path

from app.migration.sqlite_inspector import inspect_sqlite_database


def create_legacy_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE produits (
            id INTEGER PRIMARY KEY,
            reference TEXT NOT NULL,
            designation TEXT NOT NULL,
            marque TEXT,
            categorie TEXT,
            prix_achat REAL,
            prix_vente REAL,
            stock_actuel INTEGER,
            stock_min INTEGER,
            unite TEXT,
            oem_reference TEXT
        );
        CREATE TABLE mouvements_stock (
            id INTEGER PRIMARY KEY,
            produit_id INTEGER,
            type TEXT NOT NULL,
            quantite INTEGER NOT NULL,
            stock_avant INTEGER,
            stock_apres INTEGER,
            created_at TEXT,
            FOREIGN KEY (produit_id) REFERENCES produits (id)
        );
        CREATE TABLE achats (id INTEGER PRIMARY KEY);
        CREATE TABLE achat_lignes (id INTEGER PRIMARY KEY);
        CREATE TABLE clients (id INTEGER PRIMARY KEY);
        CREATE TABLE fournisseurs (id INTEGER PRIMARY KEY);
        CREATE TABLE paiements (id INTEGER PRIMARY KEY);
        CREATE TABLE ventes (id INTEGER PRIMARY KEY);
        CREATE TABLE vente_lignes (id INTEGER PRIMARY KEY);
        INSERT INTO produits VALUES (1, 'R-1', 'Filter', NULL, 'Filters', 1, 2, 5, 1, 'pcs', NULL);
        INSERT INTO mouvements_stock VALUES (1, 1, 'entree', 5, 0, 5, '2026-01-01T00:00:00');
        """
    )
    connection.commit()
    connection.close()


def test_inspection_is_read_only_and_reports_inventory_counts(tmp_path):
    source = tmp_path / "legacy.db"
    create_legacy_database(source)
    original_bytes = source.read_bytes()

    report = inspect_sqlite_database(source)

    assert source.read_bytes() == original_bytes
    assert report["checks"]["sqlite_integrity_check"] == "ok"
    assert report["checks"]["inventory_totals"]["product_count"] == 1
    assert report["checks"]["inventory_totals"]["current_stock_quantity_sum"] == 5
    assert report["checks"]["inventory_movements"]["latest_movement_stock_disagreements"] == 0
    assert report["checks"]["products"]["missing_brand_rows"] == 1


def test_inspection_rejects_unrecognized_schema(tmp_path):
    source = tmp_path / "unknown.db"
    sqlite3.connect(source).close()

    try:
        inspect_sqlite_database(source)
    except ValueError as error:
        assert "does not match" in str(error)
    else:
        raise AssertionError("Expected unsupported schema to be rejected")
