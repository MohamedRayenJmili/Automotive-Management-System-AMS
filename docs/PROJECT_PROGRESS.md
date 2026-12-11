# AMS project progress

**Snapshot date:** 2026-12-11
**Current state:** Phase 4 workflows, a vehicle-fitment catalog foundation, and
an initial sales/quotes browser workflow are implemented.
**Important:** This is a local prototype, not a production-ready business system.

This file is a handoff and planning snapshot. The canonical phase order and exit
checks remain in [roadmap.md](./roadmap.md).

## Status at a glance

| Area | Status | Notes |
|---|---|---|
| Project architecture and database proposal | Complete; owner review remains | Modular monolith, FastAPI, PostgreSQL, React/Vite; see [DATABASE_DESIGN.md](./DATABASE_DESIGN.md). |
| PostgreSQL foundation | Implemented; release hardening remains | Local PostgreSQL was at `0007_vehicle_fitments`; migrations `0008_product_ttc_price` and `0009_product_sale_tax_rate` add separate TTC price and tax-rate fields. Vehicle and fitment tables remain empty. |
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
- Supplier-invoice product entry needs only purchase price HT and calculates
  both sale price HT and sale price TTC. The normal supplier-invoice path is
  selected by default in product creation and editing; typing/changing purchase
  HT updates a live summary with purchase HT, sale HT, TTC, margin, and TVA.
  Margin defaults to 35% below 100 TND and 30% otherwise. The TVA rate defaults
  to 19% and is editable per product. The saved product fields are sale HT,
  sale TTC, and the rate that links them.
- Product edit has one purchase-price input. Saving unrelated product details
  does not silently replace existing sale prices; changing purchase price,
  margin, TVA rate, or an explicit HT override saves the recalculated pair.
- Assujetti/company invoice and quote lines use the sale HT price and show the
  selected TVA. Non-assujetti documents use the saved TTC price and show TTC
  only. A new line defaults its TVA rate from the product. If an older product
  has no TTC price, the workspace falls back to its existing sale price until
  the owner enters/recalculates a paired price.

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
  placement action. Invoice/quote lines can be added to a draft before stock is
  placed; issuing an invoice still enforces available stock.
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
- Product prices are stored in the catalog as an HT/TTC pair and can be
  calculated from purchase HT; manual HT overrides remain available. Purchase
  documents preserve their own line prices but do not silently overwrite the
  catalog price.

### Vehicle compatibility catalog

- Added organization-scoped reusable vehicle variants, with fields for make,
  model, generation, model/body codes, trim, engine code/description,
  displacement, fuel type, power, production years, and notes.
- Added product-to-vehicle fitments with separate fitment-year ranges, source
  name, original application text, notes, and archive state.
- Allowed an OEM reference to be shared across different products while
  retaining duplicate protection for the same product and source namespace.
- Added authenticated APIs to search/create/update variants and create/list/
  archive fitments. The product list shows concise vehicle summaries; the
  product compatibility dialog retains the detailed specification and source
  text.
- Added migration `0007_vehicle_fitments`; it creates schema only. No vehicles,
  product fitments, ABSEL records, or other catalog data were inserted.
- Added migration `0008_product_ttc_price` to retain the calculated TTC sale
  price alongside the HT catalog price. Existing catalog rows are not assigned
  an inferred TTC value; the new field stays nullable until a user reviews and
  saves a product's price pair.
- Added migration `0009_product_sale_tax_rate` to retain the tax rate associated
  with each product's HT/TTC price pair. Existing rows are not backfilled with
  an assumed rate.

### Database, tests, and documentation

- Applied migration `0006_tax_and_settlement` locally; earlier migrations
  support quote document numbering and permissions. The latest local schema
  previously recorded is `0007_vehicle_fitments`; migrations `0008` and `0009`
  are pending application.
- Added a permission correction migration: administrators receive all Phase 4
  permissions; staff do not receive audit-log access.
- Added API tests for catalog uniqueness and identifiers, pricing, document
  rounding/numbering, stock effects and reversals, payments, party types,
  stocktakes, imports, PDF handling, reporting, and staff authorization.
- Final verification for this snapshot:
  - **30 tests passed, 1 skipped**.
  - Ruff lint passed for the application, tests, and new migration.
  - Alembic offline SQL generation passed through `0009_product_sale_tax_rate`;
    the new migrations have not yet been applied to the local database.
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
3. **No automotive fitment data has been populated.** The reusable vehicle and
   product-fitment schema and manual UI are ready, but vehicle records and
   applications remain empty. Before importing ABSEL or other sources, verify
   licensing, preview/normalize the source rows, and reconcile ambiguous
   application text; do not silently treat third-party catalog data as
   authoritative.
4. **Prices and valuation are not an accounting cost method.** Inventory value
   uses on-hand quantity multiplied by the manually maintained product purchase
   price. FIFO, weighted-average costing, and shop-specific cost layers are not
   implemented.
5. **Tax and invoice compliance is not certified.** Product pricing defaults
   the editable TTC calculation rate to 19%; the rate used on each assujetti
   document line is visible/editable and defaults from the product where
   available. Accountant confirmation is still required for actual product tax
   classifications, applicable rates, stamp amounts, discounts, document
   wording, numbering, and report totals. The operator-selected remise and 10%
   minimum markup are implemented against the stored purchase price, which must
   stay current and use the same HT/TTC basis as the document. For inherited
   stock with unknown cost, discounts are blocked but no-remise sales are
   permitted with a warning because profit cannot be verified.
6. **PDF rendering depends on an optional package and platform runtime.** The
   missing-renderer path and API response were tested; install and verify the
   optional renderer on the target Windows machine before relying on real PDFs.
7. **Production/release readiness is incomplete.** There is no configured
   GitHub Actions CI workflow, no clean-machine upgrade rehearsal, no verified
   backup/restore drill, and no Tauri installer or signed release.
8. **Database downgrade was not run against the live database.** The current
   database contains user data; do not test destructive downgrade operations
   against it. Use a disposable database/backup for upgrade/downgrade testing.
9. **This is still a prototype.** A passing test suite and local migration do
   not replace business-owner review, production backup procedures, an
   accountant's approval, or a clean-machine release rehearsal.

## Recommended next work

Use the sequence below as the handoff plan. Start with safe database/CI
verification, then finish the shop workflows. Data migrations and compliance
work may run in parallel only after owner-provided inputs are available. Do not
import catalog or legacy business data as part of routine development.

### Owner inputs that unblock later work

- Provide the old application's approved export or a read-only copy plus a
  separate verified backup. Keep the original unchanged and record checksums
  for the supplied copy.
- Decide which legacy history must be preserved and how old locations,
  duplicate product references, and current stock quantities should map into
  AMS. The importer must report unresolved differences rather than silently
  choose values.
- Ask the shop's accountant to confirm applicable tax regimes/rates, stamp
  amounts, document wording, numbering rules, and which report totals belong in
  a declaration. These rules must not be inferred from examples.
- Supply vehicle/part compatibility files and confirm that their licensing
  permits storing and using the data. ABSEL/Misfat matching is not yet done;
  any source data must be reviewed before import.
- Confirm French/Arabic screen wording and RTL expectations before the
  localization phase.

### Work package A: Setup, migration, and CI hardening

1. The last recorded local database revision is `0007_vehicle_fitments`.
   Before testing the pending `0008_product_ttc_price` and
   `0009_product_sale_tax_rate` upgrades or any
   downgrades, create a disposable PostgreSQL database and a verified backup.
   Never test destructive downgrade operations on the shop's working database.
2. Rehearse a clean install through all Alembic revisions, including the
   `0006` → `0007`, `0007` → `0008`, and `0008` → `0009` upgrades. Check
   foreign keys, tenant boundaries, indexes, OEM-reference uniqueness
   behavior, backup/restore, and that migrations do not seed catalog data.
3. Configure Alembic's schema-aware comparison. The current `alembic check`
   invocation does not include non-default schemas and therefore reports
   existing tables as new; make the drift check compare `core`, `catalog`,
   `inventory`, `commerce`, and `system` against model metadata.
4. Add CI for backend lint/tests, PostgreSQL migration smoke tests, frontend
   TypeScript/build, and migration-head checks. Run it in a clean environment
   and document how to reproduce failures locally.

**Exit evidence:** a clean database reaches head, schema comparison is
meaningful, the backup restores to a separate database, and CI passes without
touching the user's working data.

### Work package B: Finish the browser workflows (Phase 5)

Implement and verify these screens using existing authenticated APIs where
possible; add backend endpoints only when a required operation is missing.

1. **Parties:** create, search, update, and deactivate customers/suppliers;
   include clear validation and empty states.
2. **Purchases and payments:** select a supplier, create/edit/validate a
   purchase, choose receipt locations, post stock receipts, record supplier
   payments, and show balances/reversals. Keep purchase document line prices
   distinct from manually maintained catalog prices.
3. **Stocktakes:** start a count, enter quantities by location, review
   discrepancies, and post auditable adjustments. Prevent accidental double
   posting.
4. **Product imports:** connect the existing CSV/XLSX preview, validation,
   all-or-nothing apply, and import-history APIs to a UI. Make row errors
   actionable and never silently overwrite existing products.
5. **Reports and administration:** expose management summaries, audit history,
   and remaining shop settings with date/currency filters. Clearly label
   management summaries as non-official declarations.
6. **Dashboard:** define the needed stats API and show useful stock, low-stock,
   and recent-activity indicators; do not duplicate business calculations in
   React.
7. **Quality pass:** standardize loading/empty/error states, keyboard and
   screen-reader behavior, responsive layouts, and confirmation for
   irreversible actions. Add browser tests for staff creation, purchase
   receipt, sale, payment, stocktake, and import preview/apply. Keep existing
   inventory and sales/quotes workflows green.

**Exit evidence:** a shop user can complete the agreed day-in-the-shop flows
from the UI, and tests cover both API rules and the critical UI journeys.

### Work package C: Add a reviewed vehicle-catalogue import

The schema, manual vehicle editing, reusable fitments, OEM identifiers, and
product UI are ready; the tables are intentionally empty. Start only after the
owner provides a source whose terms permit use.

1. Record each source's name, edition/date, file checksum, and usage
   restrictions.
2. Build a preview-first CSV/XLSX import for products, OEM references, and
   vehicle applications. Preserve every original application string and row
   reference; never infer or discard unclear engine/body/year details.
3. Normalize make/model/generation/engine variants into reusable vehicle
   records. Report duplicate SKUs/references, ambiguous applications,
   incomplete rows, and likely duplicate vehicles for human review.
4. Provide a reviewable ABSEL-to-Misfat mapping step rather than automatically
   merging products. Keep source identifiers and accepted match provenance.
5. Apply only accepted rows in one transaction, retain an import audit/report,
   and make repeated imports safe and explicit about already-imported records.
   Test malformed years, continuation rows, shared OEM references, and
   one-product-to-many-vehicles cases with synthetic fixtures.

**Exit evidence:** the owner can inspect a dry-run report, resolve exceptions,
approve the mapping, apply a small authorized sample, and reconcile every
accepted source row. No such data is included in this snapshot.

### Work package D: Plan and perform the legacy SQLite migration (Phase 3)

1. Inspect the approved export/read-only copy and produce a schema, row-count,
   duplicate, and unmapped-field report.
2. Agree mappings for users/roles, products/identifiers, locations, stock, and
   historical documents that must be retained. Do not assume current balances
   prove the historical stock ledger.
3. Implement a repeatable dry-run importer that reports conflicts and proposed
   stock adjustments without writing to the source or target.
4. Load a disposable target, reconcile per-product/per-location quantities and
   ledger totals, review exceptions with the owner, and rehearse rollback and
   restore.
5. Import approved data only after signoff; archive reports and source
   checksums alongside the migration record.

**Exit evidence:** source/target totals reconcile, no unresolved high-impact
rows remain, reruns are safe, and the verified backup restores.

### Work package E: Resolve compliance and localization (Phase 6)

1. Obtain accountant decisions on TVA regimes/rates, stamp duty, remise rules,
   numbering, required invoice/quote text, and which report totals belong in a
   declaration.
2. Convert approved decisions into explicit tests and update backend/UI
   behavior only where those rules require it.
3. Export required management data (including XLSX where approved), add audit
   and error-reporting screens, and reconcile figures against independent
   calculations.
4. Complete French/Arabic translations, RTL layout, date/number formatting,
   and owner review of terminology.

**Exit evidence:** accountant-approved examples match system documents and
independently calculated reports; translations and RTL receive owner review.

### Work packages F–G: Package Windows and prepare releases (Phases 7–8)

1. Build the Tauri shell and Python sidecar with loopback-only service binding
   and data stored outside the install directory.
2. Test install, start/stop, upgrade, uninstall, backup, and restore on a clean
   Windows machine. Verify an upgrade preserves real user data.
3. Add Windows CI/release builds, versioned artifacts, signing/updater
   configuration, rollback instructions, and a manual recovery path.
4. Audit release contents and logs for secrets, local databases, catalog
   datasets, and unreviewed user data.

**Exit evidence:** a clean-machine user can install, upgrade, recover, and
uninstall without data loss; release artifacts are versioned and reviewed.

## Remaining work and effort estimate

Estimates are **engineering effort**, not promises or elapsed calendar time.
They assume one developer familiar with the repository, a working local
environment, and focused implementation. At roughly 4–6 focused hours per
working day, 20–30 hours is about one working week. Owner/accountant feedback,
old-app access, catalog licensing, and clean-machine setup can add waiting time.

| Work package | Remaining work | Estimate | Depends on / exit evidence |
|---|---|---:|---|
| **A. Setup, migration, CI hardening** | Disposable upgrade/restore rehearsal, schema-aware Alembic comparison, CI, and clean-environment setup verification. | **8–14 h** | Requires a disposable PostgreSQL database and verified backup. |
| **B. Phase 5 browser workflows** | Parties, purchases/payments, stocktakes, imports, reports/settings, dashboard, accessibility, and UI journeys. | **35–60 h** | Existing APIs are the starting point; preserve inventory and sales/quotes behavior. |
| **C. Vehicle catalogue import** | Source review/licensing, normalization, preview, ABSEL/Misfat mapping, import audit/reconciliation. | **12–24 h**, plus source/owner review | **Blocked** until an authorized dataset is provided; current tables remain empty. |
| **D. Phase 3 legacy import** | Inspect approved export, field map, dry-run importer, conflict report, stock/ledger reconciliation, restore test. | **20–40 h**, plus owner review | **Blocked** until legacy data and reconciliation choices are provided. |
| **E. Phase 6 compliance and localization** | Accountant-approved rules, report exports/reconciliation, audit/error UI, French/Arabic/RTL. | **30–50 h**, plus accountant time | Requires approved tax/document rules and Phase 5 UI. |
| **F. Phase 7 Windows packaging** | Tauri shell, Python sidecar, persistent data path, installer, clean-machine lifecycle/upgrade tests. | **40–70 h** | Requires native build setup and a clean Windows test machine. |
| **G. Phase 8 releases and safe updates** | Windows release CI, versioned artifacts, signing/updater, rollback/recovery docs, data/secret audit. | **20–35 h** | Depends on a stable, tested installer. |

### Indicative timeline and dependencies

At **20–30 focused engineering hours per week**, plan for roughly:

1. **Week 1:** Work Package A (about 2–4 focused days), then begin B. Get CI,
   clean-database migration/restore evidence before relying on upgrades.
2. **Weeks 1–3:** Work Package B (about 1.5–3 weeks). Complete and test the
   shop workflows while preserving inventory and sales/quotes.
3. **In parallel, after authorized vehicle data is supplied:** Work Package C
   (about 2–5 focused days). Waiting for licensing/source review is not included.
4. **After legacy export and owner mapping decisions:** Work Package D (about
   1–2 weeks), plus owner review and data-access time.
5. **After Phase 5 and accountant decisions:** Work Package E (about 1–3 weeks),
   plus accountant review. Do not finalize legal wording or tax rules by
   inference.
6. **After the core workflows are stable:** Work Package F (about 2–4 weeks),
   followed by G (about 1–2 weeks) once the installer has passed clean-machine
   tests.

Work Packages C and D can run independently of one another and partly alongside
B, but both depend on external data and owner review. E depends on B and
accountant decisions. G depends on F. The end-to-end calendar can therefore be
longer than the engineering-hour sum when approvals, data, or clean test
machines are unavailable.

### Overall planning ranges

- **Next usable browser prototype:** Foundation hardening + remaining Phase 5
  work is roughly **43–74 engineering hours**, or around **2–4 working weeks**
  at 20–30 focused hours/week. This excludes vehicle/legacy data imports and
  accountant approval.
- **Prototype with reviewed vehicle catalogue data:** add Work Package C, for
  approximately **55–98 engineering hours**, plus source licensing/review.
- **Prototype with reviewed vehicle and legacy data and compliance-oriented
  reports:** add Work Packages C, D, and E, for approximately **105–188 hours**
  total, plus owner/accountant review and data-access delays.
- **Packaged and release-ready Windows application:** all listed work totals
  approximately **165–293 hours**, or roughly **6–15 working weeks** at
  20–30 focused hours/week, plus external review and clean-machine testing.

Treat the lower bound as an optimistic case. New legacy-data anomalies,
Windows native PDF dependencies, or accountant-required changes could extend
these ranges. Data-access, licensing, and approval delays are calendar time and
are not included in engineering hours. Re-estimate after the Phase 5 screens
and authorized source files are reviewed.
