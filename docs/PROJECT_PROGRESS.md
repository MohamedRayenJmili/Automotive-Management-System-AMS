# AMS project progress

**Snapshot date:** 2026-12-09
**Current state:** Phase 4 backend workflows are implemented; sales and quotes
now have an initial browser workflow.
**Important:** This is a local prototype, not a production-ready business system.

This file is a handoff and planning snapshot. The canonical phase order and exit
checks remain in [roadmap.md](./roadmap.md).

## Status at a glance

| Area | Status | Notes |
|---|---|---|
| Project architecture and database proposal | Complete; owner review remains | Modular monolith, FastAPI, PostgreSQL, React/Vite; see [DATABASE_DESIGN.md](./DATABASE_DESIGN.md). |
| PostgreSQL foundation | Implemented; additional release hardening remains | Local PostgreSQL is migrated through `0006_tax_and_settlement`. |
| Existing SQLite/legacy-app migration | Pending owner inputs | No source database has been migrated. Stock and historical business-record decisions remain open. |
| Inventory prototype | Implemented | Product management, storage locations, stock ledger, balances, and movement history. |
| Phase 4 shop-workflow APIs | Implemented and tested | Catalog, parties, sales, quotes, purchases, payments, stocktakes, imports, reports, audit, and optional PDF output. |
| Workflow frontend | Partially implemented | Inventory screens plus a sales/quotes workspace; other Phase 4 workflows still need dedicated screens. |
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
- Added draft, edit, validate, and cancel flows for sale, quote, and purchase documents.
- A purchase requires a supplier; a sale can be a walk-in transaction.
- Quotes use sale prices and sequential `DEV` numbers, but validation does not
  reserve or change inventory and quote documents cannot receive payments.
- Added a browser workspace for sales and quotes: searchable products, customer
  details, per-document tax mode and operator-selected remise, settlement
  selection, draft recovery, validation, PDF download, and recent document
  reprints. Product forms include full descriptions and brand selection,
  inherited/unknown-cost, no-TVA private-purchase, and supplier-invoice pricing
  paths. The standard supplier path suggests 35% markup below 100 TND or 30%
  otherwise, plus a configurable TVA preview; staff can override suggested
  prices. Product rows show their stock locations and offer a direct stock
  placement action.
- Assujetti documents accept explicit per-line TVA rates and display HT/TVA;
  non-assujetti documents reject TVA rates and display TTC only. Payment method
  is independent of the operator-selected remise; selected methods are recorded
  as full payment, while unpaid sales have no automatic payment. Every sale and
  quote must retain at least 10% markup over the stored purchase price on each
  line. With unknown purchase cost, no-remise sales are allowed but discounts
  are blocked and the UI warns that profit cannot be verified. Quotes do not
  affect stock or payments. These rules still need accountant confirmation
  before business use.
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
- The monthly summary is not an official tax declaration. No TVA rate or
  stamp-duty amount is assumed.

### Imports and PDF output

- Added CSV/XLSX product import preview, row validation, all-or-nothing commit,
  import history, and audit records. Limits are 5 MB and 5,000 rows.
- Required import columns are `internal_reference` and `designation`; optional
  columns include unit, brand, category, minimum stock, prices, and notes.
- Added lazy, optional WeasyPrint document rendering. The API reports a clear
  service error when the optional renderer/runtime is unavailable.
- Added a French A4 invoice/quote layout based on the provided paper example.
  Successful invoice PDF exports are recorded; subsequent invoice exports
  receive a full-page `DUPLICATA` watermark.
- Product catalog prices are manually maintained. Purchase documents preserve
  their own line prices but do not silently overwrite the catalog price.

### Database, tests, and documentation

- Applied migration `0006_tax_and_settlement` locally; previous migrations
  support quote document numbering and permissions.
- Added a permission correction migration: administrators receive all Phase 4
  permissions; staff do not receive audit-log access.
- Added API tests for catalog uniqueness and identifiers, pricing, document
  rounding/numbering, stock effects and reversals, payments, party types,
  stocktakes, imports, PDF handling, reporting, and staff authorization.
- Final verification at this snapshot:
  - **28 tests passed, 1 skipped**, including read-only checks against local
    PostgreSQL.
  - Ruff lint passed for the application, tests, and new migration.
  - Python compilation passed.
  - Alembic offline SQL generation passed; local database revision is
    `0006_tax_and_settlement`.
  - Frontend TypeScript/Vite production build passed.
- Updated [README.md](../README.md), [development.md](./development.md), and
  [roadmap.md](./roadmap.md).

## Known limitations and decisions still needed

1. **Most Phase 4 workflows do not yet have dedicated screens.** Sales and
   quotes now have a browser workflow; purchases, party management, payments,
   imports, stocktakes, and reports remain API-only. Keep the existing
   inventory screens working as the remaining workflow pages are added.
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
5. **Tax and invoice compliance is not certified.** The interface does not
   assume a TVA rate; rates are entered per line for assujetti documents. The
   operator-selected remise and 10% minimum markup are implemented against the
   stored product purchase price, which must stay current and use the same HT or
   TTC basis as the document. For inherited stock with unknown cost, discounts
   are blocked but no-remise sales are permitted with a warning because profit
   cannot be verified. Tax treatment, discounts, stamp amounts, document
   wording, numbering, and report totals need validation with the shop's
   accountant before business use.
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

Continue through the approved roadmap, preserving the existing inventory
screens and the newly authorized sales/quotes workflow.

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
- Confirm French/Arabic screen wording and RTL expectations before the
  localization phase.

### Next milestone: Phase 5 frontend

1. Add dedicated web screens for parties, purchases/payments, stocktakes,
   imports, reports, and settings; preserve the inventory and sales/quotes
   workflows.
2. Provide consistent loading, empty, validation, and server-error states
   across those workflows.
3. Add UI-level tests for sales and purchases and administrator account
   management; exercise the full flow through the UI rather than direct
   database edits.
4. Complete French/Arabic translation and right-to-left layout work in the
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
| **B. Phase 5: usable web workflows** | Complete parties, purchases/payments, stocktakes, imports, settings, dashboard/stats, shared loading/error states, UI integration tests, and accessibility pass; preserve inventory and sales/quotes workflows. | **35–60 h** (about 1.5–3 working weeks) | Backend Phase 4 APIs are ready. Dashboard needs a stats endpoint. Keep the existing inventory and sales/quotes workflows working. |
| **C. Phase 3: legacy import** | Inspect approved export/schema, field mapping, dry-run importer, conflict reporting, stock/ledger reconciliation, repeatability, and backup restoration verification. | **20–40 h** (about 1–2 working weeks), plus owner review | **Blocked** until old-app data/export and reconciliation choices are provided. Add 1–3+ days of business review as a separate calendar dependency. |
| **D. Phase 6: reports and compliance** | XLSX declarations export, dashboard KPIs, audit UI, error reporting, French/Arabic translation and RTL review, independently reconcile figures, accountant review. | **30–50 h** (about 1–3 working weeks), plus accountant time | Depends on Phase 5 UI and approved tax/numbering rules. Accountant approval is external and not included in engineering hours. |
| **E. Phase 7: Windows desktop packaging** | Tauri shell, Python sidecar, persistent data paths, loopback-only service, installer, clean-VM install/upgrade/uninstall tests. | **40–70 h** (about 2–4 working weeks) | Requires Rust/MSVC setup and a clean Windows test machine. Include a verified data-preserving upgrade. |
| **F. Phase 8: release and safe updates** | Windows CI/release builds, versioned artifacts, signing/updater setup, rollback and manual recovery documentation, secret/data audit. | **20–35 h** (about 1–2 working weeks) | Depends on a stable Phase 7 installer. |

### Overall planning ranges

- **Next usable browser prototype:** Foundation hardening + remaining Phase 5
  work is roughly **43–74 engineering hours**, or around **2–4 working weeks**
  at 20–30 focused hours/week. This excludes Phase 3 data import and accountant
  approval.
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
