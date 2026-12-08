param(
    [switch]$NoStart
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot

Set-Location $repoRoot

$python = (Get-Command py -ErrorAction Stop).Source
& $python -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
if ($LASTEXITCODE -ne 0) {
    throw "Python 3.11 or later is required."
}

if (-not (Test-Path .\.venv\Scripts\python.exe)) {
    & $python -3 -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to create the project virtual environment."
    }
}

& .\.venv\Scripts\python.exe -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) {
    throw "Failed to upgrade pip."
}
& .\.venv\Scripts\python.exe -m pip install -e ".\backend[dev]"
if ($LASTEXITCODE -ne 0) {
    throw "Failed to install backend dependencies."
}

$envPath = Join-Path $repoRoot "backend\.env"
if (-not (Test-Path -LiteralPath $envPath)) {
    $secret = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
    $adminPassword = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(18))"
    @"
AMS_DATABASE_URL=postgresql+psycopg://ams:ams@127.0.0.1:5432/ams
AMS_MIGRATION_DATABASE_URL=
AMS_ENVIRONMENT=development
AMS_SECRET_KEY=$secret
AMS_BOOTSTRAP_ADMIN_USERNAME=admin
AMS_BOOTSTRAP_ADMIN_PASSWORD=$adminPassword
AMS_BOOTSTRAP_ORGANIZATION_NAME=AMS Organization
AMS_BOOTSTRAP_SHOP_NAME=Main Shop
AMS_BOOTSTRAP_SHOP_CODE=MAIN
"@ | Set-Content -LiteralPath $envPath -Encoding ascii
    Write-Host "Created backend\.env with a generated local admin password."
    Write-Host "Read backend\.env to get the admin password; do not share or commit it."
}

if (-not $NoStart) {
    docker compose up -d postgres
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to start PostgreSQL with Docker Compose."
    }
    $deadline = (Get-Date).AddSeconds(60)
    do {
        Start-Sleep -Seconds 2
        docker compose exec -T postgres pg_isready -U ams -d ams
        $ready = $LASTEXITCODE -eq 0
    } while (-not $ready -and (Get-Date) -lt $deadline)

    if (-not $ready) {
        throw "PostgreSQL did not become ready within 60 seconds."
    }

    Set-Location .\backend
    & ..\.venv\Scripts\python.exe -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) {
        throw "Alembic migration failed. The database was not reset."
    }
    Write-Host "Database is ready. Start the API and frontend using docs\development.md."
}
