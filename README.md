
# Automotive Management System

AMS is a local-first automotive spare-parts inventory application. The current
deliverable is a first functional prototype: authenticated product management,
storage locations, auditable stock receipts/issues/transfers/adjustments, stock
balances, and movement history.

## Run locally (Windows + PowerShell)

Requirements: Python 3.11+, Docker Desktop with Compose, Node.js 20+.

```powershell
py .\scripts\start_ams.py
```

The launcher creates/updates the Python environment, starts local PostgreSQL,
runs database migrations, installs frontend dependencies when missing, and
starts the API and web interface. Keep `backend/.env` private; a new install
stores its generated initial admin password there. Press **Ctrl+C** in the
launcher terminal to stop the API and frontend.

Open `http://127.0.0.1:5173` to use AMS. API documentation is available at
`http://127.0.0.1:8000/api/docs`.

## Verify

```powershell
Set-Location .\backend
py -m pytest -q
py -m ruff check app tests
Set-Location ..\frontend
npm.cmd run build
```

The API tests exercise login, permissions, product lookup, location creation,
stock posting, transfers, movement history, and rejection of negative stock.
PostgreSQL-specific integration tests require a running local PostgreSQL service.
Administrators can create staff accounts from the User accounts section; account
creation is also restricted by the API, so staff cannot create further accounts.

## Scope and limitations

- The prototype is for local evaluation, not production deployment.
- It does not import data from the legacy SQLite database.
- Sales, purchases, customers, suppliers, finance, synchronization, backup/
  restore automation, and Tauri packaging are not implemented.
- Review [the database proposal](docs/DATABASE_DESIGN.md) and
  [the migration report](docs/MIGRATION_REPORT.md) for design status and legacy
  data issues before using real business data.
