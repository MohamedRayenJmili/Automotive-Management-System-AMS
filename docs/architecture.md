# Architecture & coding conventions

GestiPieces v3 is a **local-first Windows desktop application** for a car-parts
shop in Tunisia. This document describes the intended layers, the data flow, and
the mandatory conventions. The conventions exist because the previous (v2)
workspace had exactly the bugs listed below — each convention is a scar tissue
from a real failure.

## Layers

| Layer | Technology | Role |
|-------|-----------|------|
| Desktop shell | Tauri v2 + Rust (Phase 6) | Windows window, installer, future updater. Not built before Phase 6. |
| UI | React + TypeScript + Vite + Tailwind (Phase 4) | Login, produits, tiers, documents, stock, imports, declarations, settings, dashboard. |
| API | Python 3.11+ / FastAPI (Phases 1–3) | Auth, validation, business rules, PDF/export, DB access. |
| Persistence | SQLModel / SQLAlchemy + SQLite | All shop data in one SQLite file on the shop PC. |
| Tooling | PowerShell scripts, GitHub Actions | Setup, backup, CI, releases. |

**Data flow:** shop user → React UI → local API (`http://127.0.0.1:8000/api/...`)
→ SQLModel → SQLite file. Git/GitHub sits entirely outside this path: code and
installers only.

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
- **C4 — Absolute, env-configurable paths.** `DATA_DIR`, `BACKUPS_DIR`,
  `EXPORTS_DIR`, `IMPORTS_DIR` are resolved to absolute paths from settings at
  startup, defaulting under `backend/`, overridable via `GESTIPIECES_DATA_DIR`.
  `DATABASE_URL` is built from the absolute data dir. Never a relative
  `sqlite:///./data/...` URL — the DB location must not depend on the current
  working directory.
- **C5 — Loopback binding by default.** The API binds `127.0.0.1` unless
  `GESTIPIECES_HOST` is explicitly set (e.g. for a deliberate local-network use
  case).
- **C6 — Startup seed.** On startup, if the `users` table is empty, create an
  admin user from `GESTIPIECES_ADMIN_USERNAME` / `GESTIPIECES_ADMIN_PASSWORD`
  (dev default `admin`/`admin` only when `DEBUG=1`, with a printed warning to
  change it). Also seed a default `societe` row if absent. This must never crash
  startup — see C2.
- **C7 — Tests are part of every phase.** pytest + FastAPI `TestClient` against a
  temporary SQLite DB (path injected via env before import). Minimum smoke set:
  `GET /api/health`, `POST /api/auth/login`, `GET /api/produits`, and the C1
  no-double-prefix assertion. CI runs lint (ruff) + pytest on every push.
- **C8 — Backups use the SQLite online backup API** into `backend/backups/`
  (gitignored), with a tested restore-to-clean-folder procedure before live use.
- **C9 — Tunisia defaults:** devise TND, TVA 19%, fiscal stamp (timbre) settings,
  fr/ar i18n with RTL support, sequential document numbering per type. Calculations
  and legal wording must be validated with the shop's accountant before real
  invoicing — code is not a compliance certification.

## Business data model (target)

Defined in `backend/app/models/` during Phase 1–3:

- **Users & roles** — clerk / owner / admin, active flag, JWT auth.
- **Societe & settings** — company info, tax IDs, TVA regime, stamp duty, numbering counters.
- **Catalogue** — products (reference/OEM, brand, category, prices, VAT, barcode, location, stock thresholds), brands, categories.
- **Tiers** — one table for customers/suppliers (`client` / `fournisseur` / `les_deux`) with contact and tax identifiers.
- **Documents** — sales/purchases/returns/inventory documents + lines: type, sequential number, regime, dates, discounts, VAT/totals, payment state, lifecycle (brouillon → validé → annulé).
- **Stock & finance** — stock movements, payments, monthly declarations, audit log.
- **Imports** — CSV/XLSX import configurations and history.

## Key business rules (from the plan)

- Validating a sales document decreases stock (rejected if it would go negative);
  a purchase increases it; each records a stock movement. Cancelling reverses them.
- Payments: amount must be > 0 and ≤ outstanding; status impayé → partiel → payé.
- Inventory count writes an adjustment movement and updates product stock.
