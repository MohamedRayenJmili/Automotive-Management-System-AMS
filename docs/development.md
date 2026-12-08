# Development workflow (local inventory prototype)

This is the workflow Phase 1 must implement. Commands assume Windows 11 +
PowerShell; paths relative to the repository root.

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
history. It is an inventory prototype, not a production-ready release.

## Tests & lint

```powershell
Set-Location .\backend
..\.venv\Scripts\python.exe -m pytest
..\.venv\Scripts\ruff check .
```

CI (`.github/workflows/ci.yml`) runs exactly these on every push.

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
