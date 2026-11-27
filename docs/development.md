# Development workflow (target spec for Phase 1)

This is the workflow Phase 1 must implement. Commands assume Windows 11 +
PowerShell; paths relative to the repository root.

## Requirements

- Windows 10/11, Python 3.11+ via the Python Launcher (`py.exe`)
- Node.js 20+ (only from Phase 4, frontend)
- Rust + MSVC build tools (only from Phase 6, Tauri shell)

## One-time setup

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-dev.ps1
```

Creates a project-local `.venv`, installs backend dev dependencies, and writes
`backend/.env` **only if it does not already exist**. Never overwrites an
existing `.env` or database.

## Run the backend

```powershell
Set-Location .\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

API at `http://127.0.0.1:8000`; interactive docs at
`http://127.0.0.1:8000/api/docs`.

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
| `GESTIPIECES_DATA_DIR` | `<repo>/backend/data` | Absolute dir for the SQLite DB (C4) |
| `GESTIPIECES_SECRET_KEY` | dev-only value | JWT signing key — must be changed for real use |
| `GESTIPIECES_ADMIN_USERNAME` | `admin` | Seeded admin on first start (C6) |
| `GESTIPIECES_ADMIN_PASSWORD` | `admin` only when `DEBUG=1` | Seeded admin password |
| `DEBUG` | `0` | Debug mode (uvicorn reload, dev defaults) |
| `GESTIPIECES_HOST` | `127.0.0.1` | Bind address — loopback by default (C5) |

`.env` is gitignored and must never be committed (ADR-0005).

## Working rules

- Follow the conventions in [architecture.md](architecture.md) (C1–C9). They are
  mandatory, not suggestions.
- Every new router/endpoints gets a test in the same change.
- Commit often, small; never commit `*.db`, `.env`, backups, exports.
