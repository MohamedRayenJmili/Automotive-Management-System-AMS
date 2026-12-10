# Architecture & coding conventions

GestiPieces v3 is a **local-first Windows desktop application** for a car-parts
shop in Tunisia. This document describes the intended layers, the data flow, and
the mandatory conventions. The conventions exist because the previous (v2)
workspace had exactly the bugs listed below — each convention is a scar tissue
from a real failure.

## Layers

| Layer | Technology | Role |
|-------|-----------|------|
| Desktop shell | Tauri v2 + Rust (Phase 7) | Windows window, installer, future updater. Not built before packaging phase. |
| UI | React + TypeScript + Vite (prototype) | Login, product search/create, locations, stock movements, balances, movement history. |
| API | Python 3.11+ / FastAPI (prototype) | Local auth, inventory endpoints, validation, transaction posting, database access. |
| Persistence | SQLAlchemy + PostgreSQL | One local PostgreSQL database for the initial shop deployment. |
| Tooling | PowerShell scripts, GitHub Actions | Setup, backup, CI, releases. |

**Data flow:** shop user → React UI → local API (`http://127.0.0.1:8000/api/...`)
→ SQLAlchemy → local PostgreSQL. Git/GitHub sits outside the runtime data path.

## Mandatory conventions

- **C1 — Single ownership of the `/api` prefix.** Each router file declares only
  its resource prefix, e.g. `APIRouter(prefix="/produits")`. The aggregate router
  in `backend/app/api/main.py` is mounted **once** in `backend/app/main.py` with
  `app.include_router(api_router, prefix="/api")`. Final routes are therefore
  `/api/produits`, `/api/auth/login`, … A route smoke test must assert that **no**
  registered route path starts with `/api/api`.
- **C2 — Timezone-aware UTC datetimes only.** Every datetime field uses
  `Field(default_factory=lambda: datetime.now(timezone.utc))`. Never
  `datetime.utcnow()` — current SQLModel/SQLAlchemy rejects naive datetimes on
  insert and crashes startup.
- **C3 — Optional/native dependencies are imported lazily.** Libraries that need
  OS-native libraries (e.g. WeasyPrint → GTK/`libgobject`) must be imported
  **inside the function that uses them**, wrapped in `try/except`, with a clear
  error message if unavailable. The application must always import and start on a
  bare Windows PC; PDF generation is a feature that can degrade, not a boot
  requirement.
- **C4 — Environment-configurable database settings.** PostgreSQL connection URLs
  use `AMS_DATABASE_URL` and migration URLs use `AMS_MIGRATION_DATABASE_URL`.
  Use absolute, environment-configurable paths for export/import/backup artifacts
  if they are introduced; never derive their location from an untrusted working
  directory.
- **C5 — Loopback binding by default.** Run Uvicorn on `127.0.0.1`. Deliberate
  LAN access requires a reviewed network and authentication configuration.
- **C6 — Explicit first-admin bootstrap.** If the database has no users and
  `AMS_BOOTSTRAP_ADMIN_PASSWORD` is configured, startup creates the initial
  organization, shop, admin, role, permissions, and missing reference units.
  Never use a default production password. The setup script generates local
  secrets and does not overwrite an existing `backend/.env`.
- **C7 — Tests are part of every phase.** pytest against PostgreSQL plus FastAPI
  `TestClient` smoke tests where the API exists. Minimum smoke set:
  `GET /api/health`, `POST /api/auth/login`, `GET /api/produits`, and the C1
  no-double-prefix assertion. CI runs lint (ruff) + pytest on every push.
- **C8 — PostgreSQL backups use a tested dump/restore procedure** with protected
  local storage and a restore-to-clean-database test before live use.
- **C9 — Tunisia defaults:** devise TND, TVA 19%, fiscal stamp (timbre) settings,
  fr/ar i18n with RTL support, sequential document numbering per type. Calculations
  and legal wording must be validated with the shop's accountant before real
  invoicing — code is not a compliance certification.

## Business data model (target)

Defined in `backend/app/models/`:

- **Users & roles** — clerk / owner / admin, active flag, JWT auth.
- **Societe & settings** — company info, tax IDs, TVA regime, stamp duty, numbering counters.
- **Catalogue** — products (reference/OEM, brand, category, prices, VAT, barcode, location, stock thresholds), brands, categories, reusable vehicle variants, and product-vehicle fitments. Fitments retain technical variant details and source application text; they are not preloaded from a third-party catalog.
- **Tiers** — one table for customers/suppliers (`client` / `fournisseur` / `les_deux`) with contact and tax identifiers.
- **Documents** — sales/purchases/returns/inventory documents + lines: type, sequential number, regime, dates, discounts, VAT/totals, payment state, lifecycle (brouillon → validé → annulé).
- **Stock & finance** — stock movements, payments, monthly declarations, audit log.
- **Imports** — CSV/XLSX import configurations and history.

## Key business rules (from the plan)

- Validating a sales document decreases stock (rejected if it would go negative);
  a purchase increases it; each records a stock movement. Cancelling reverses them.
- Payments: amount must be > 0 and ≤ outstanding; status impayé → partiel → payé.
- Inventory count writes an adjustment movement and updates product stock.

The first prototype implements product create/search, shop-scoped storage
locations, and atomic receipt/issue/transfer/adjustment posting with a ledger and
balance projection. Sales/purchasing and their document workflows are not part of
this prototype.
