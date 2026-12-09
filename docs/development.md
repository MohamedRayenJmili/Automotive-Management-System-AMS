# Development workflow (local AMS prototype)

Commands assume Windows 11 + PowerShell; paths are relative to the repository
root.

## Requirements

- Windows 10/11, Python 3.11+ via the Python Launcher (`py.exe`)
- Node.js 20+ (only from Phase 4, frontend)
- Rust + MSVC build tools (only from Phase 6, Tauri shell)

## One-time setup

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-postgres.ps1
```

Creates a project-local `.venv`, installs backend dependencies, creates a local
`backend/.env` with generated credentials if it does not exist, starts the
Docker Compose PostgreSQL service, and runs Alembic migrations. It never replaces
an existing `.env` or database.

## Run the backend

```powershell
Set-Location .\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

API at `http://127.0.0.1:8000`; interactive docs at
`http://127.0.0.1:8000/api/docs`.

## Run the web prototype

In another PowerShell window:

```powershell
Set-Location .\frontend
npm.cmd install
npm.cmd run dev
```

Open `http://127.0.0.1:5173`. Sign in with the generated username/password in
`backend/.env`. The Vite development server proxies API requests to the local
FastAPI service.

The UI currently supports product creation/search, location creation, opening
stock, receipt, issue, transfer, adjustments, balance review, and movement
history. Phase 4 shop workflows are available through the API and interactive
OpenAPI docs at `/api/docs`; dedicated workflow pages are a later phase.

## Phase 4 workflows

The backend exposes catalog brands/categories and product identifiers, target
margin price calculation, customer/supplier records, draft/validated/cancelled
sales and purchase documents, payments, stock alerts and valuation, stocktakes,
CSV/XLSX product import, monthly management summaries, audit logs, and optional
PDF rendering.

Imports require `internal_reference` and `designation`; optional columns are
`unit_code`, `brand`, `category`, `minimum_stock`, `purchase_price`, `sale_price`,
and `notes`. CSV decimal values use a dot. The entire import is rejected when
any row has an error.

Tax rates and stamp amounts have no assumed defaults. Reports are management
summaries and are not certified tax declarations. Valuation uses current product
purchase prices as an estimate, excluding unpriced quantities; it does not
implement FIFO or weighted-average accounting. Product purchase prices remain
manually maintained and are not overwritten by purchase documents.

PDF generation loads WeasyPrint lazily. Install the optional extra from
`backend` with `..\\.venv\\Scripts\\python.exe -m pip install -e ".[pdf]"`.

## Tests & lint

```powershell
Set-Location .\backend
..\.venv\Scripts\python.exe -m pytest
..\.venv\Scripts\ruff check app tests
```

GitHub Actions CI is not configured yet; run these checks locally before
publishing changes.

## Environment variables (see `backend/.env.example`)

| Variable | Default | Purpose |
|----------|---------|---------|
| `AMS_DATABASE_URL` | `postgresql+psycopg://ams:ams@127.0.0.1:5432/ams` | PostgreSQL runtime connection |
| `AMS_MIGRATION_DATABASE_URL` | runtime URL | Optional migration-only connection |
| `AMS_ENVIRONMENT` | `development` | Runtime environment label |
| `AMS_SECRET_KEY` | generated locally by setup | Signs short-lived local access tokens |
| `AMS_BOOTSTRAP_ADMIN_USERNAME` | `admin` | Initial administrator username |
| `AMS_BOOTSTRAP_ADMIN_PASSWORD` | generated locally by setup | Initial administrator password |

`.env` is gitignored and must never be committed (ADR-0005).

## Working rules

- Follow the conventions in [architecture.md](architecture.md) (C1–C9). They are
  mandatory, not suggestions.
- Every new router/endpoints gets a test in the same change.
- Commit often, small; never commit `*.db`, `.env`, backups, exports.
