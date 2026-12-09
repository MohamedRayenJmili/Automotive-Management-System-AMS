# AMS project progress

**Snapshot date:** 2026-12-09
**Current state:** Phase 4 backend workflows are implemented and verified.
**Important:** This is a local prototype, not a production-ready business system.

This file is a handoff and planning snapshot. The canonical phase order and exit
checks remain in [roadmap.md](./roadmap.md).

## Status at a glance

| Area | Status | Notes |
|---|---|---|
| Project architecture and database proposal | Complete; owner review remains | Modular monolith, FastAPI, PostgreSQL, React/Vite; see [DATABASE_DESIGN.md](./DATABASE_DESIGN.md). |
| PostgreSQL foundation | Implemented; additional release hardening remains | Local PostgreSQL is running and migrated through `0004_product_price_constraints`. |
| Existing SQLite/legacy-app migration | Pending owner inputs | No source database has been migrated. Stock and historical business-record decisions remain open. |
| Inventory prototype | Implemented | Product management, storage locations, stock ledger, balances, and movement history. |
| Phase 4 shop-workflow APIs | Implemented and tested | Catalog, parties, documents, payments, stocktakes, imports, reports, audit, and optional PDF output. |
| Workflow frontend | Not started | Existing web UI remains inventory-focused; Phase 4 workflows are accessible through `/api/docs`. |
| Compliance, packaging, releases | Not started | Tax/legal review, Windows desktop packaging, CI/release automation, and upgrade tests remain. |

## Work completed

### Application and access

- Implemented the local-first FastAPI/PostgreSQL backend and React/Vite web
  application within the existing modular-monolith layout.
- Added authenticated product, storage-location, and inventory workflows.
- Stock changes are recorded in an inventory ledger, with guarded balance
  updates and checks that prevent negative stock.
- Added administrator-controlled staff account creation. Staff cannot create
  further accounts or read the audit log.
- Added a development-only local password recovery path and the Python launcher
  for starting the local services, applying migrations, and running the web app.

### Catalog and pricing APIs

- Added optional product purchase and sale prices.
- Added brand and hierarchical category creation/listing, product identifiers
  for OEM/manufacturer/aftermarket/barcode/supplier references, and a target
  gross-margin sale-price calculator.
- Added case-insensitive uniqueness constraints and non-negative product-price
  validation.
- The calculator distinguishes gross margin from markup and returns explicit
  tax-exclusive and tax-inclusive estimates.

### Parties, sales, purchases, and payments

- Added customer/supplier/both records with create, list, and update operations.
- Added draft, edit, validate, and cancel flows for sale and purchase documents.
- A purchase requires a supplier; a sale can be a walk-in transaction.
- Document lines snapshot product references and descriptions. Totals use
  decimal arithmetic and three-decimal currency rounding.
- Validation creates shop/type/year sequential numbers and ledger-backed stock
  issue or receipt movements.
- Sales cannot validate without sufficient stock. Cancellation creates a
  reversal movement and is rejected if the reversal would create negative stock.
- Payments support recording, outstanding-balance checks, and reversal.
  Documents cannot be cancelled while posted payments remain.

### Inventory operations and reporting

- Added low-stock alerts and a clearly labeled inventory valuation estimate.
- Added stocktake snapshots, item counts, discrepancy reconciliation, and
  auditable adjustment postings.
- Added currency-filtered monthly management summaries and shop-scoped audit
  log queries.
- The monthly summary is not an official tax declaration. No legal tax,
  stamp-duty, or invoice defaults are assumed.

### Imports and PDF output

- Added CSV/XLSX product import preview, row validation, all-or-nothing commit,
  import history, and audit records. Limits are 5 MB and 5,000 rows.
- Required import columns are `internal_reference` and `designation`; optional
  columns include unit, brand, category, minimum stock, prices, and notes.
- Added lazy, optional WeasyPrint document rendering. The API reports a clear
  service error when the optional renderer/runtime is unavailable.
- Product catalog prices are manually maintained. Purchase documents preserve
  their own line prices but do not silently overwrite the catalog price.

### Database, tests, and documentation

- Applied PostgreSQL migrations through
  `0004_product_price_constraints` on the local PostgreSQL database.
- Added a permission correction migration: administrators receive all Phase 4
  permissions; staff do not receive audit-log access.
- Added API tests for catalog uniqueness and identifiers, pricing, document
  rounding/numbering, stock effects and reversals, payments, party types,
  stocktakes, imports, PDF handling, reporting, and staff authorization.
- Final verification at this snapshot:
  - **24 tests passed**, including read-only checks against local PostgreSQL.
  - Ruff lint passed.
  - Python compilation passed.
  - Alembic offline SQL generation passed; local database revision is
    `0004_product_price_constraints`.
  - Frontend TypeScript/Vite production build passed.
- Updated [README.md](../README.md), [development.md](./development.md), and
  [roadmap.md](./roadmap.md).

## Known limitations and decisions still needed

1. **The main web screens do not yet expose Phase 4 workflows.** Sales,
   purchases, parties, payments, imports, stocktakes, and reports are API-only.
   The existing UI still covers the inventory prototype.
2. **The legacy SQLite application/data have not been imported.** The old app
   and a verified copy/export of its database have not yet been supplied for
   inspection. Stock-location reconciliation and preservation of historical
   sales, purchases, and payments need owner approval before any import.
3. **No automotive fitment catalog has been populated.** IVECO Daily C-series,
   PSA, Volkswagen Group, Isuzu, Mitsubishi, and other vehicle compatibility
   data require a verified source or the old application's approved export.
   Do not assume third-party catalog data may be copied or scraped without
   permission.
4. **Prices and valuation are not an accounting cost method.** Inventory value
   uses on-hand quantity multiplied by the manually maintained product purchase
   price. FIFO, weighted-average costing, and shop-specific cost layers are not
   implemented.
5. **Tax and invoice compliance is not certified.** Tax rates, discounts, stamp
   amounts, numbering, and wording need validation with the shop's accountant
   before business use.
6. **PDF rendering depends on an optional package and platform runtime.** The
   missing-renderer path and API response were tested; install and verify the
   optional renderer on the target Windows machine before relying on real PDFs.
7. **Production/release readiness is incomplete.** There is no configured
   GitHub Actions CI workflow, no clean-machine upgrade rehearsal, no verified
   backup/restore drill, and no Tauri installer or signed release.
8. **Database downgrade was not run against the live database.** The current
   database contains user data; do not test destructive downgrade operations
   against it. Use a disposable database/backup for upgrade/downgrade testing.
9. **Changes are uncommitted.** Preserve the current worktree and local database;
   no commit, push, or merge was requested for this work.

## Recommended next work

The earlier instruction was to follow the approved roadmap before revisiting
the proposed faster sales/panier UX. Keep that scope boundary: implement the
roadmap frontend first, then evaluate the UX redesign as a deliberate follow-up.

### Owner inputs that unblock later work

- Provide the old application's approved export or a read-only copy plus a
  separate verified backup. Do not send the only original database for
  modification.
- Decide which legacy history must be preserved and how old locations,
  duplicate product references, and current stock quantities should map into
  AMS. The importer must report unresolved differences rather than silently
  choose values.
- Ask the shop's accountant to confirm applicable tax regimes/rates, stamp
  amounts, document wording, numbering rules, and which report totals belong in
  a declaration. These rules must not be inferred from examples.
- Identify authorized sources for vehicle/part compatibility data, including
  licensing terms. The listed IVECO, PSA, Volkswagen Group, Isuzu, and
  Mitsubishi coverage is a target, not a populated or verified catalog.
- Review the Phase 5 page list and languages before implementation; the
  previously proposed sales UX redesign remains deferred until the roadmap
  frontend is in place.

### Next milestone: Phase 5 frontend

1. Review the current UI and choose a small, consistent API-client/data-fetching
   foundation. Avoid adding every roadmap dependency at once unless the pages
   need them.
2. Add the Phase 4 pages and navigation: dashboard/stats, products, parties,
   documents, stock, imports, and settings.
3. Connect the existing inventory screens to the same API client and provide
   clear loading, empty, validation, and server-error states.
4. Add UI-level tests for a clerk completing a sale/purchase and an administrator
   managing accounts; exercise the full flow through the UI rather than direct
   database edits.
5. Complete French/Arabic translation and right-to-left layout work in the
   planned localization phase.

### Parallel preparation: Phase 3 legacy data

- Request the old application files or, preferably, a vendor-supported export
  and a separately verified copy of its database.
- Keep the original read-only. Produce a mapping and reconciliation report
  before writing imported data.
- Resolve how duplicate/current stock, locations, and historical commercial
  records should be represented. Test import and rollback on a disposable
  database, not the live prototype database.

## Remaining work and effort estimate

Estimates are **engineering effort**, not promises or elapsed calendar time.
They assume one developer familiar with the repository, a working local
environment, and focused implementation. At roughly 4–6 focused hours per
working day, 20–30 hours is about one working week. Owner/accountant feedback,
old-app access, catalog licensing, and clean-machine setup can add waiting time.

| Priority / milestone | Remaining work | Estimate | Depends on / exit evidence |
|---|---|---:|---|
| **A. Safe continuation and foundation hardening** | Review/commit decision, disposable-database migration rehearsal, backup/restore procedure and test, CI workflow, clean setup verification, close model/migration gaps. | **8–14 h** (about 2–4 focused days) | Use a disposable DB and a verified backup. Exit when a clean setup and restore are repeatable and automated checks run on pushes. |
| **B. Phase 5: usable web workflows** | API client and shared form/error patterns; products, parties, documents, inventory/stocktakes, import, settings, dashboard/stats; UI integration tests and accessibility pass. | **45–70 h** (about 2–4 working weeks) | Backend Phase 4 APIs are ready. Dashboard needs a stats endpoint. Keep the existing inventory UI working. |
| **C. Phase 3: legacy import** | Inspect approved export/schema, field mapping, dry-run importer, conflict reporting, stock/ledger reconciliation, repeatability, and backup restoration verification. | **20–40 h** (about 1–2 working weeks), plus owner review | **Blocked** until old-app data/export and reconciliation choices are provided. Add 1–3+ days of business review as a separate calendar dependency. |
| **D. Phase 6: reports and compliance** | XLSX declarations export, dashboard KPIs, audit UI, error reporting, French/Arabic translation and RTL review, independently reconcile figures, accountant review. | **30–50 h** (about 1–3 working weeks), plus accountant time | Depends on Phase 5 UI and approved tax/numbering rules. Accountant approval is external and not included in engineering hours. |
| **E. Phase 7: Windows desktop packaging** | Tauri shell, Python sidecar, persistent data paths, loopback-only service, installer, clean-VM install/upgrade/uninstall tests. | **40–70 h** (about 2–4 working weeks) | Requires Rust/MSVC setup and a clean Windows test machine. Include a verified data-preserving upgrade. |
| **F. Phase 8: release and safe updates** | Windows CI/release builds, versioned artifacts, signing/updater setup, rollback and manual recovery documentation, secret/data audit. | **20–35 h** (about 1–2 working weeks) | Depends on a stable Phase 7 installer. |

### Overall planning ranges

- **Next usable browser prototype:** Foundation hardening + Phase 5 is roughly
  **53–84 engineering hours**, or around **2–5 working weeks** at 20–30 focused
  hours/week. This excludes Phase 3 data import and accountant approval.
- **Prototype with reviewed legacy data and compliance-oriented reports:**
  add Phase 3 and Phase 6, for approximately **103–174 hours total** from this
  snapshot, plus owner/accountant review and data-access delays.
- **Packaged and release-ready Windows application:** all listed work totals
  approximately **163–279 hours**, or roughly **6–14 working weeks** at
  20–30 focused hours/week, plus external review and clean-machine testing.

Treat the lower bound as an optimistic case. New legacy-data anomalies,
Windows native PDF dependencies, or accountant-required changes could extend
these ranges. Re-estimate after the old application's export and Phase 5 page
scope are reviewed.
