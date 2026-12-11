
# Automotive Management System

AMS is a local-first automotive spare-parts management application. The current
prototype includes authenticated inventory operations and Phase 4 shop-workflow
APIs for catalog data, customers/suppliers, sales and purchases, payments,
stocktakes, import preview/history, reports, audit logs, and optional PDF output.
The browser prototype includes inventory and product editing plus a sales/quotes
workspace with customer details, tax mode, discounts, invoice validation, PDF
download, and reprints.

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
stock effects, payments, stocktakes, reports, and authorization. The browser
supports inventory/product maintenance and sales/quotes; use the local API docs
at `http://127.0.0.1:8000/api/docs` for the other Phase 4 workflows.
Administrators can create staff accounts from the User accounts section;
account creation is also restricted by the API, so staff cannot create accounts
or view the audit log.

## Product prices and invoices

- Enter supplier-invoice purchase cost as HT. The normal supplier pricing path
  calculates sale HT from the selected margin (30% by default, or 35% below
  100 TND), then calculates and displays customer TTC using the selected
  product TVA rate. Both sale prices and that rate are saved with the product;
  changing the purchase HT in product editing updates the preview immediately.
- Assujetti/company invoices use the catalog sale HT and show TVA. Non-assujetti
  invoices use the TTC price and do not show TVA. The selected product TVA rate
  is the default line rate on a new document; if no rate is saved, the editable
  19% default is used. The rate can be changed on the invoice line.
- Products with unknown inherited cost and private/closing-stock purchases
  retain their separate pricing paths. The private/closing-stock edit path
  preserves both current sale prices.
- A purchase document records its own line prices but does not silently
  overwrite catalog prices.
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
- The database/API also support `sale_price_ttc` and `sale_tax_rate`; the
  current bulk-import template does not yet expose these columns. Use the
  product pricing form to maintain the HT/TTC pair.
- PDF rendering is optional. From `backend`, install it with
  `..\\.venv\\Scripts\\python.exe -m pip install -e ".[pdf]"`. The endpoint
  returns a clear service error if the renderer or native runtime is missing.

## Scope and limitations

- The prototype is for local evaluation, not production deployment.
- The legacy SQLite database and vehicle catalogues have not been imported.
- Dedicated pages for purchases, party management, payments, imports,
  stocktakes, and reports; declarations exports; accountant-approved tax rules;
  synchronization; backup/restore automation; and Tauri packaging remain
  future work. Sales and quotes do have a browser workflow.
- Migrations `0008_product_ttc_price` and `0009_product_sale_tax_rate` are
  pending application to the existing local database (last recorded at
  `0007_vehicle_fitments`). The launcher applies migrations on startup; make a
  verified backup and follow the migration rehearsal plan before testing schema
  upgrades on business data.
- Review [the database proposal](docs/DATABASE_DESIGN.md) and
  [the migration report](docs/MIGRATION_REPORT.md) for design status and legacy
  data issues before using real business data.
