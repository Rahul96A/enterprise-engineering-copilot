# Local development helper (Windows)
$ErrorActionPreference = "Stop"
if (-not (Test-Path .venv)) {
  py -3.12 -m venv .venv
}
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
$env:APP_ENV = "development"
$env:LLM_PROVIDER = "mock"
$env:EMBEDDING_PROVIDER = "local"
$env:OBJECT_STORAGE_PROVIDER = "local"
$env:DATABASE_URL = "sqlite+aiosqlite:///./data/dev.db"
$env:DATABASE_URL_SYNC = "sqlite:///./data/dev.db"
New-Item -ItemType Directory -Force -Path data | Out-Null
.\.venv\Scripts\python.exe -m scripts.seed
Write-Host "Starting API on :8000"
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --reload --port 8000
