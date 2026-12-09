
# Automotive Management System

AMS is a local-first automotive spare-parts management application. The current
prototype includes authenticated inventory operations and Phase 4 shop-workflow
APIs for catalog data, customers/suppliers, sales and purchases, payments,
stocktakes, import preview/history, reports, audit logs, and optional PDF output.

## Run locally (Windows + PowerShell)

Requirements: Python 3.11+, Docker Desktop with Compose, Node.js 20+.

```powershell
py .\scripts\start_ams.py
```

The launcher creates/updates the Python environment, opens Docker Desktop if
needed, starts local PostgreSQL, runs database migrations, installs frontend
dependencies when missing, and starts the API and web interface. Keep
`backend/.env` private; a new install stores its generated initial admin
password there. Press **Ctrl+C** in the launcher terminal to stop the API and
frontend.

Open `http://127.0.0.1:5173` to use AMS. API documentation is available at
`http://127.0.0.1:8000/api/docs`.

If the admin password in `backend/.env` does not work because the database
already contained an admin account, reset it explicitly (this does not delete
or reset any other data). On the local sign-in page, choose **Reset local
administrator password**, enter a new password twice, then return to sign-in.
This recovery form is available only from the same computer in development
mode.

```powershell
Set-Location .\backend
..\.venv\Scripts\python.exe ..\scripts\reset_admin_password.py --confirm
```

The command sets the admin password to `AMS_BOOTSTRAP_ADMIN_PASSWORD` in
`backend/.env`; it never prints the password.

## Verify

```powershell
Set-Location .\backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\ruff.exe check app tests
Set-Location ..\frontend
npm.cmd run build
```

The API tests cover permissions, catalog imports, document totals and numbering,
stock effects, payments, stocktakes, reports, and authorization. The current
web screens still focus on inventory; use the local API docs at
`http://127.0.0.1:8000/api/docs` to exercise the Phase 4 workflows.
Administrators can create staff accounts from the User accounts section;
account creation is also restricted by the API, so staff cannot create accounts
or view the audit log.

## Phase 4 API notes

- Product purchase and sale prices are optional. A purchase document records its
  own line prices but does not silently overwrite the catalog price.
- Sales may be walk-in; purchases require a supplier. Sales reduce stock and
  purchases receive stock only when validated. Reversals/cancellations are
  audited and cannot make stock negative.
- Tax rates, discounts, stamp amounts, and currency are explicit document
  inputs. The monthly summary is a management reconciliation, not an official
  tax declaration or legal invoice certification.
- Inventory valuation is an estimate based on on-hand quantity times the
  manually maintained current product purchase price. Unpriced stock is shown
  separately; FIFO and weighted-average accounting are not implemented.
- Product imports accept `.csv` and `.xlsx` (up to 5 MB / 5,000 rows). Required
  columns: `internal_reference`, `designation`. Optional columns:
  `unit_code`, `brand`, `category`, `minimum_stock`, `purchase_price`,
  `sale_price`, and `notes`. Preview errors block the whole import.
- PDF rendering is optional. From `backend`, install it with
  `..\\.venv\\Scripts\\python.exe -m pip install -e ".[pdf]"`. The endpoint
  returns a clear service error if the renderer or native runtime is missing.

## Scope and limitations

- The prototype is for local evaluation, not production deployment.
- It does not import data from the legacy SQLite database.
- The Phase 4 workflows are available through the API; dedicated workflow pages,
  declarations exports, accountant-approved tax rules, synchronization,
  backup/restore automation, and Tauri packaging remain future work.
- Review [the database proposal](docs/DATABASE_DESIGN.md) and
  [the migration report](docs/MIGRATION_REPORT.md) for design status and legacy
  data issues before using real business data.
