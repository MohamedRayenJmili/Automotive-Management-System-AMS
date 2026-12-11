# Phased roadmap

Order matters: **make one clean local run dependable first, protect the data,
then build the shop workflows, then the UI, then package and ship.** Each phase
has an exit check; do not start the next phase until it passes. "Done" means
verified by running, not by code existing.

## Phase 0 — Repository, documents, plan (this phase)

- New git repository with clean layout and `.gitignore` (no DBs, no `.env`, no data).
- README, architecture/conventions, this roadmap, dev-workflow spec, ADRs.
- Empty labeled placeholders for `backend/`, `frontend/`, `src-tauri/`, `scripts/`,
  `.github/workflows/`.

**Exit check:** fresh clone contains docs only; `git status` clean; no secrets or
data files anywhere in history.

## Phase 1 — Database architecture (complete, pending owner review)

- Complete database design proposal in `docs/DATABASE_DESIGN.md`.
- Resolve PostgreSQL versus SQLite conflict before implementing migrations.

## Phase 2 — PostgreSQL foundation

- `backend/`: `pyproject.toml`, `app/core/` (PostgreSQL configuration and
  session management), `app/models/` (V1 SQLAlchemy entities with UTC-aware
  timestamps), Alembic migrations, and `backend/tests/` (PostgreSQL fixtures and
  constraints).
- PostgreSQL development environment: installed server or Docker Compose,
  least-privilege runtime role, migration role, and environment-based URLs.
- Initial seed data for units and permissions after unresolved data decisions are
  approved.
- `scripts/setup-postgres.ps1`, `backend/.env.example`, CI workflow
  `.github/workflows/ci.yml` (ruff + pytest).

**Exit check:** PostgreSQL is created on a clean machine, Alembic upgrade and
downgrade succeed, models match the migration, foreign-key and uniqueness tests
pass, UTC timestamp tests pass, and PostgreSQL integration tests are green.

## Phase 3 — Existing SQLite migration

- Read-only inspection report completed in `docs/MIGRATION_REPORT.md`; the
  repeatable inspector is `scripts/inspect_legacy_sqlite.py`.
- Preflight found legacy stock-location and current-stock reconciliation
  decisions that must be resolved before implementing/running the importer.
- Preserve the original and make a separately verified backup before target
  writes. Sales/purchasing/payment rows require an approved preservation plan
  because those modules are outside the V1 schema.
- Import and role-permission checks remain pending the migration decisions.

**Exit check:** import a verified copy with no unresolved rows, compare source
and destination counts/totals, reconcile the inventory ledger, test repeatability,
and verify backup restoration and access controls.

## Phase 4 — Core shop workflows (backend)

- The first inventory-only functional prototype is implemented: authenticated
  product create/search/update, storage locations, and ledger-backed inventory
  transactions with balances and movement history.
- Product pricing, margin calculator, brands/categories, product identifiers,
  third-party CRUD, and sale/purchase document draft/validation/cancellation are
  implemented and API-tested.
- Product catalog prices retain sale HT, sale TTC, and the TVA rate used to
  calculate the pair. Supplier-invoice product entry defaults to purchase HT,
  calculates sale HT using a 35% margin below 100 TND or 30% otherwise, and
  displays the corresponding TTC price live using the editable 19% default TVA
  rate. Assujetti/company documents use HT plus TVA; non-assujetti documents use
  TTC only. Existing products are not given inferred TTC/rate values by schema
  migration.
- The browser has product creation/editing and a sales/quotes workspace. Product
  lines can be added to a draft before stock placement; invoice validation
  still enforces stock. Product-edit price inputs and save behavior are
  documented in `docs/PROJECT_PROGRESS.md`.
- Reusable vehicle variants and product fitments are stored in organization-
  scoped catalog tables. APIs and the product interface support searching and
  reusing vehicle variants, capturing technical specifications/source text,
  summarizing fitments on product rows, and archiving links. No catalog data is
  seeded; later imports require source review and explicit validation.
- Validation calculates rounded line/document totals, allocates sequential
  numbers, and posts ledger movements. Payment posting/reversal, stock alerts,
  stocktakes, estimated valuation, monthly management summaries, audit queries,
  CSV/XLSX import preview/history, and optional WeasyPrint output are implemented.
- Migrations through `0007_vehicle_fitments` have been applied to the local
  PostgreSQL database per the latest recorded status. Migrations
  `0008_product_ttc_price` and `0009_product_sale_tax_rate` are implemented and
  covered by tests/offline SQL generation, but remain pending application to
  that database. Perform an upgrade rehearsal on a disposable database and
  verify a backup before applying them to business data.
- The legacy SQLite importer remains deferred under Phase 3 pending
  reconciliation decisions.

**Exit check:** an agreed "day in the shop" scenario (sell, buy, pay, count
stock, print invoice) is exercised through synthetic API tests without hand
edits in the DB. Local tests, backend lint, frontend build, and PostgreSQL
migration checks pass. Legal tax/numbering compliance and production readiness
remain pending owner/accountant review.

## Phase 5 — Frontend and shop workflows (in progress)

- The current browser is React + TypeScript + Vite with a `/api` proxy. It
  includes inventory/product management, product placement and fitment
  maintenance, and an invoice/quote workspace with customer details, tax mode,
  remise, payment method, draft recovery, validation, PDF download, and
  reprints.
- Product prices are entered as HT. The normal supplier flow previews HT sale
  price and TTC customer price live from purchase HT, margin, and the saved
  product TVA rate. Keep the product-level HT/TTC defaults synchronized with
  invoice mode: companies use HT plus TVA; non-assujetti customers use TTC.
- Remaining screens: parties, purchases/payments, stocktakes, imports, reports,
  administration/settings, and dashboard. Add a stats endpoint for dashboard
  KPIs instead of duplicating business calculations in React.
- Vite development proxy targets `127.0.0.1:8000`; production assets are built
  by Vite. Existing API test coverage does not replace browser workflow tests.

**Exit check:** owner and clerk complete the agreed day-in-the-shop scenario
through the UI; TypeScript/Vite production build passes and assets are served by
the backend; UI/API integration tests cover invoice/quote price selection,
party creation, purchase receipt, payment, stocktake, and import preview/apply.

## Phase 6 — Reports, compliance, polish

- Monthly declarations export (XLSX), dashboard KPIs, audit trail UI, error
  reporting, full fr/ar translation review.
- Validate VAT/stamp rules, numbering and legal wording with the shop's accountant.

**Exit check:** monthly figures reconcile with an independent calculation.

## Phase 7 — Windows desktop package

- Tauri v2 shell + Rust entrypoint (written and compiled on Windows this time),
  Python sidecar launch, loopback-only binding, persistent data dir outside the
  install folder, installer + upgrade/uninstall tests on a clean VM.

**Exit check:** installer works on a clean Windows machine; upgrade preserves the
DB; app starts/stops cleanly.

## Phase 8 — DevOps: CI releases & safe updates

- GitHub Actions build/release workflow validated on a clean Windows runner;
  versioned releases; Tauri updater keys/signatures; rollback + manual update
  procedure documented.

**Exit check:** a signed update installs on a test PC and preserves local shop
data; release assets contain no secrets and no DB files.

## Explicit non-goals for now

- No hosted/cloud database. PostgreSQL remains local for V1; centralized or
  distributed database models require a later architecture decision.
- No auto-update before Phase 7; no code-signing certificate purchase before
  packaging works (Tauri signing keys are free; Authenticode is optional).
