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

## Phase 1 — Backend + DB baseline (first code)

- `backend/`: `pyproject.toml` (or requirements), `app/core/` (config with
  env vars & absolute paths per C4, database engine with WAL + foreign keys +
  backup helper per C8, security: JWT + password hashing), `app/models/`
  (User, Societe — tz-aware per C2), `app/api/` (auth router: login/me/users;
  settings router: societe + backup endpoint; health route), `app/main.py`
  mounting the aggregate router once per C1.
- Startup seed per C6. Lazy-import rule C3 respected from day one.
- `backend/tests/`: smoke tests per C7 (health, login, no `/api/api`, produits
  route exists) against a temp DB.
- `scripts/setup-dev.ps1`, `backend/.env.example`, CI workflow
  `.github/workflows/ci.yml` (ruff + pytest).

**Exit check:** from a fresh clone on a clean Windows machine — run setup, start
uvicorn, `GET /api/health` → 200, `POST /api/auth/login` with the seeded admin →
token, `GET /api/produits` → 200 (empty list), `pytest` green, CI green.

## Phase 2 — Protect local business data

- Stable, explicit data directory policy; manual + scheduled backup, retention,
  and a **tested restore to a clean folder**.
- Migration script v1 (`gp2/gestipieces.db`) → v3 schema; tested on a **copy**,
  row counts and totals compared, original never touched.
- Role permission checks (clerk vs owner) covered by tests.

**Exit check:** restore a backup on a clean profile and reconcile users, products
and document totals; migration diff report on a copy of the real v1 DB.

## Phase 3 — Core shop workflows (backend)

- Produits CRUD + search + price calculator; marques/categories.
- Tiers CRUD. Documents: create/edit/validate/cancel for vente & achat, line
  totals, VAT regime, stamp duty, sequential numbering, stock movements, PDF
  invoice generation (WeasyPrint, lazily imported per C3).
- Payments, stock alerts/movements/inventory/valuation, declarations service,
  CSV/XLSX import with preview + history, audit log.

**Exit check:** an agreed "day in the shop" scenario (sell, buy, pay, count
stock, print invoice) completed via API tests with synthetic data — no hand edits
in the DB.

## Phase 4 — Frontend

- React + TS + Vite + Tailwind + shadcn-style components, react-router, axios
  client with baseURL `/api`, TanStack Query, zustand, i18next fr/ar + RTL + TND.
- Pages: login, dashboard (requires a new backend `/api/dashboard/stats`
  endpoint), produits, tiers, documents, stock, imports, declarations, settings.
- Vite dev proxy `/api` → `127.0.0.1:8000`; production build served by FastAPI.

**Exit check:** owner and clerk complete the Phase-3 scenario through the UI;
`npm run build` green and served by the backend; UI/API integration tests.

## Phase 5 — Reports, compliance, polish

- Monthly declarations export (XLSX), dashboard KPIs, audit trail UI, error
  reporting, full fr/ar translation review.
- Validate VAT/stamp rules, numbering and legal wording with the shop's accountant.

**Exit check:** monthly figures reconcile with an independent calculation.

## Phase 6 — Windows desktop package

- Tauri v2 shell + Rust entrypoint (written and compiled on Windows this time),
  Python sidecar launch, loopback-only binding, persistent data dir outside the
  install folder, installer + upgrade/uninstall tests on a clean VM.

**Exit check:** installer works on a clean Windows machine; upgrade preserves the
DB; app starts/stops cleanly.

## Phase 7 — DevOps: CI releases & safe updates

- GitHub Actions build/release workflow validated on a clean Windows runner;
  versioned releases; Tauri updater keys/signatures; rollback + manual update
  procedure documented.

**Exit check:** a signed update installs on a test PC and preserves local shop
data; release assets contain no secrets and no DB files.

## Explicit non-goals for now

- No hosted/cloud database (SQLite stays unless a measured need appears; SQL
  Server Express is the documented future option, decided only with evidence).
- No auto-update before Phase 7; no code-signing certificate purchase before
  packaging works (Tauri signing keys are free; Authenticode is optional).
