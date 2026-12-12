$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example (review JWT_SECRET before non-local use)."
}

$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    python -m venv --system-site-packages .venv
    & $py -m pip install -r requirements.txt
}

Write-Host "[1/4] Validating environment configuration..."
& $py -c "from app.config import get_settings; get_settings().validate_startup(); print('Config OK')"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[2/4] Applying database migrations..."
& $py -m alembic upgrade head
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[3/4] Running self-diagnostics..."
& $py -m app.diagnostics
if ($LASTEXITCODE -ne 0) {
    Write-Error "Critical startup diagnostics failed. Resolve errors above before launching."
    exit $LASTEXITCODE
}

Write-Host "[4/4] Starting The Jane Effect backend on http://127.0.0.1:8000 ..."
& $py -m uvicorn app.main:app --host 127.0.0.1 --port 8000
