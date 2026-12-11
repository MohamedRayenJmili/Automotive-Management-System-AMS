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

The UI supports product creation/search, location creation, stock movements,
balance review, and movement history. Its **Sales & quotes** workspace also
supports product selection, customer details, tax-mode selection, invoice/quote
validation, PDF download, and recent document reprints. Other Phase 4 workflows
remain available through the API and interactive OpenAPI docs at `/api/docs`.

## Phase 4 workflows

The backend exposes catalog brands/categories and product identifiers, target
margin price calculation, customer/supplier records, draft/validated/cancelled
sales, quotes, and purchase documents, payments, stock alerts and valuation,
stocktakes, CSV/XLSX product import, monthly management summaries, audit logs,
and optional PDF rendering. Quotes use sale prices and numbering but do not
reserve or change stock.

Imports require `internal_reference` and `designation`; optional columns are
`unit_code`, `brand`, `category`, `minimum_stock`, `purchase_price`, `sale_price`,
and `notes`. CSV decimal values use a dot. The entire import is rejected when
any row has an error.

The product price calculator and new document lines use an editable 19% TVA
default; this is a working default, not a legal classification or accountant
approval. Product sale HT, TTC, and the associated rate are retained together.
Product cost is maintained in the catalog and is not overwritten by purchase
documents. Stamp amount starts at zero and can be changed per document. Reports
are management summaries, not certified tax declarations. Valuation uses
current product purchase prices as an estimate, excluding unpriced quantities;
it does not implement FIFO or weighted-average accounting.

For each sale or quote, the web workspace lets the operator select
**assujetti** (the document uses sale HT and displays TVA) or
**non-assujetti** (the document uses sale TTC and shows TTC only). New document
lines default to the product TVA rate, or to the editable 19% default if no
rate is saved. The rate remains editable on each assujetti line. The operator
chooses a remise independently of payment method. At validation, every sale and
quote must retain at least 10% markup over the stored purchase price on each
line; documents are blocked if the discount breaches that floor. If the
purchase cost is unknown (such as inherited opening stock), a no-remise sale is
allowed with an explicit warning; any remise is blocked until the cost is
recorded because the minimum profit cannot be verified. A selected payment
method records full payment during invoice validation; unpaid/on-account sales
have no automatic payment.
Quotes never create payments or stock movements. These are implementation
rules, not confirmation of legal/accounting compliance; have an accountant
confirm them before operational use.

Product creation and editing support a full description and manufacturer
brand. The price form distinguishes inherited stock with unknown cost,
private/closing-stock purchases with no TVA (update cost and preserve both
existing sale prices), and supplier-invoice purchases with HT cost. The
supplier-invoice path is the default: entering purchase HT immediately previews
the suggested sale HT at 35% margin below 100 TND or 30% otherwise, plus the
sale TTC calculated with the selected product TVA rate. The operator may
override sale HT; TTC is recalculated from that override. Editing product
details alone does not silently overwrite current prices; changing purchase HT,
margin, TVA rate, or the HT override saves the new price pair. Product editing
shows one purchase-price field. Purchase documents preserve their line prices
but do not silently overwrite the product's stored purchase price. The product
list shows locations and both saved sale prices, and lets staff open a
stock-receipt form for a specific product.

The database was last recorded at Alembic revision
`0007_vehicle_fitments`; revisions `0008_product_ttc_price` and
`0009_product_sale_tax_rate` are pending locally. `scripts/setup-postgres.ps1`
and the app launcher upgrade to the current migration head. Rehearse upgrades
on a disposable database and verify backups before applying them to business
data.

PDF generation loads WeasyPrint lazily. Validated invoices, quotes, and purchase
documents use the French A4 print layout. Re-exporting a sales invoice after its
first successful PDF export adds a full-page `DUPLICATA` watermark; each
successful PDF export is recorded in the shop audit log. Install the optional
extra from `backend` with
`..\\.venv\\Scripts\\python.exe -m pip install -e ".[pdf]"`.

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
