# backend/

FastAPI + SQLAlchemy + PostgreSQL local inventory prototype.

Current functionality:

- JWT login with Argon2 password hashes and shop-scoped permissions.
- Product create/search/update/archive, storage locations, and unit listing.
- Atomic inventory receipts, issues, transfers, adjustments, stock balances,
  audit events, and movement history.
- Alembic migrations and a PostgreSQL Docker Compose service.

From the repository root, initialize the local environment and database:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup-postgres.ps1
```

Then run the API from the repository root:

```powershell
Set-Location .\backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run the frontend in a second terminal:

```powershell
Set-Location .\frontend
npm.cmd install
npm.cmd run dev
```

Open `http://127.0.0.1:5173`; API docs are at `http://127.0.0.1:8000/api/docs`.
Setup generates first-run credentials in `backend/.env`; never commit or share
that file.

Inspect the existing SQLite source without modifying it:

```powershell
Set-Location .\backend
py ..\scripts\inspect_legacy_sqlite.py --source "C:\path\to\gestipieces.db"
```

The inspector is read-only. Do not run a data import until the outstanding
decisions and backup requirements in [../docs/MIGRATION_REPORT.md](../docs/MIGRATION_REPORT.md)
are addressed.
