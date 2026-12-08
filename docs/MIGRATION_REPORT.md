# Legacy SQLite Inspection Report

**Status:** Read-only preflight completed; PostgreSQL import not run
**Inspection date:** 2026-12-08
**Scope:** Legacy SQLite schema and aggregate data-quality checks only

## Source handling

Two candidate files matching the documented legacy database locations were found. Both are byte-identical (SHA-256 `78d446a4dd4ee6583f59d98a665d93c83016c373cdd458d63f76d2ac30a119b4`, 98,304 bytes). Inspection opened the database in SQLite read-only/immutable mode. Neither source file was modified, copied, or imported.

SQLite reported `integrity_check = ok` and zero foreign-key violations.

## Source tables and row counts

| Legacy table | Rows | Initial destination assessment |
|---|---:|---|
| `produits` | 239 | V1 catalog and opening inventory candidate |
| `mouvements_stock` | 41 | V1 movement-history candidate; requires reconciliation |
| `achats` | 9 | Purchasing is outside V1 |
| `achat_lignes` | 40 | Purchasing is outside V1 |
| `clients` | 1 | Customer management is outside V1 |
| `fournisseurs` | 7 | Supplier management is outside V1 |
| `paiements` | 13 | Payments/finance are outside V1 |
| `ventes` | 1 | Sales are outside V1 |
| `vente_lignes` | 1 | Sales are outside V1 |

The V1 destination schema does not yet include tables for excluded business modules. Their rows must remain preserved in the original database and verified backup until a separately approved migration plan exists. They are not candidates for silent deletion or import into invented V1 tables.

## Product and stock quality

| Check | Result |
|---|---:|
| Products | 239 |
| Sum of current product stock | 436 |
| Duplicate references after trim/case normalization | 0 |
| Blank references or designations | 0 |
| Negative current stock, minimum stock, or prices | 0 |
| Products with no brand | 108 |
| Products with no category | 11 |
| Products with no unit | 0 |
| Distinct nonblank brand/category/unit values | 35 / 8 / 1 |
| Unit value observed | `pcs` |
| Products without any movement history | 207 |
| Movement rows | 41 |
| Movement quantity sum (gross, not a balance) | 151 |
| Movement rows with missing product or nonpositive quantity | 0 |
| Movement-chain discontinuities | 0 |
| Latest movement stock differs from product current stock | 1 |

The one current-stock disagreement is 8 units: the latest recorded movement snapshot is 2 while the product record says 10. The affected product is deliberately not identified in this report; the inspection command reports aggregates and does not print product rows.

## Structural mapping findings

- `produits.reference` is populated and unique under case-insensitive trimmed comparison; it can map to `catalog.products.internal_reference`.
- `produits.designation` is populated; `marque` and `categorie` are optional in the source and should map to organization-scoped catalog records when present.
- The only unit value found is `pcs`; proposed mapping is to the V1 `piece` unit, pending owner confirmation.
- `produits.oem_reference` may map to `catalog.product_identifiers` with type `oem`; duplicate/collision behavior still needs to be checked as part of the import plan.
- There is no placement/location column in `produits`. A shop/location mapping cannot be inferred from this database.
- `mouvements_stock.type` has `entree` and `sortie`; these correspond to receipt and issue candidates. Movement rows have positive quantities and contain before/after stock snapshots.
- Legacy movement rows have no responsible-user field. Any imported actor would have to be explicitly identified as a technical migration actor, not attributed to a real employee.
- The source schema contains sales, purchasing, payment, customer, and supplier data, but these modules are excluded from the current V1 schema.

## Safe migration status and blockers

No PostgreSQL import was run. Docker/PostgreSQL command-line tools were not available during this preflight, and more importantly, import policy is not yet resolved:

1. Approve a location strategy for all products: manually map locations, or use a clearly named temporary `Unassigned legacy stock` location and schedule physical verification.
2. Resolve how to represent the single 8-unit current-stock discrepancy (trust current stock, trust movement history, or record an approved reconciliation adjustment).
3. Confirm that `pcs` maps to the V1 `piece` unit and confirm whether product OEM references can be imported under the proposed identifier uniqueness rule.
4. Approve the treatment and retention of sales, purchase, customer, supplier, and payment records while those modules are outside V1.
5. Before any target writes, create and verify a separate source backup; preserve the original SQLite file unchanged.

Until those items are resolved, the importer should fail closed rather than invent a location, silently adjust stock, or discard out-of-scope business records.

## Reproducible inspection

After installing backend dependencies, run from the repository root:

```powershell
Set-Location .\backend
py ..\scripts\inspect_legacy_sqlite.py --source "C:\path\to\gestipieces.db"
```

The command emits JSON containing schema, row counts, a source hash, and aggregate quality checks. It opens the SQLite source read-only and does not create a backup or modify the source. Backup creation is required before a future write/import stage.
