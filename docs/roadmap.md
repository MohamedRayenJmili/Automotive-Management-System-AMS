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
- The production PostgreSQL migration has not yet been executed in this
  environment; run it and complete PostgreSQL integration tests before real use.
- Produits CRUD + search + price calculator; marques/categories.
- Tiers CRUD. Documents: create/edit/validate/cancel for vente & achat, line
  totals, VAT regime, stamp duty, sequential numbering, stock movements, PDF
  invoice generation (WeasyPrint, lazily imported per C3).
- Payments, stock alerts/movements/inventory/valuation, declarations service,
  CSV/XLSX import with preview + history, audit log.

**Exit check:** an agreed "day in the shop" scenario (sell, buy, pay, count
stock, print invoice) completed via API tests with synthetic data — no hand edits
in the DB.

## Phase 5 — Frontend

- React + TS + Vite + Tailwind + shadcn-style components, react-router, axios
  client with baseURL `/api`, TanStack Query, zustand, i18next fr/ar + RTL + TND.
- Pages: login, dashboard (requires a new backend `/api/dashboard/stats`
  endpoint), produits, tiers, documents, stock, imports, declarations, settings.
- Vite dev proxy `/api` → `127.0.0.1:8000`; production build served by FastAPI.

**Exit check:** owner and clerk complete the Phase-3 scenario through the UI;
`npm run build` green and served by the backend; UI/API integration tests.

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
