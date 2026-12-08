# Start Liquidio for manual testing: build frontend, migrate DB, serve on :8000
#   $env:OCR="1"    also install the optional OCR engine (backend\requirements-ocr.txt)
#   $env:HTTPS="1"  serve over TLS with certs\liquidio-key.pem / certs\liquidio-cert.pem
#                   (create them with: openssl req -x509 -newkey rsa:2048 -nodes -days 825 `
#                    -keyout certs\liquidio-key.pem -out certs\liquidio-cert.pem -subj "/CN=Liquidio")
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$Port = if ($env:PORT) { $env:PORT } else { 8000 }

if (-not (Test-Path .venv)) { python -m venv .venv }
$py = ".venv\Scripts\python.exe"

$req = @("backend\requirements.txt", "requirements.txt") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($req) { & $py -m pip install -q -r $req; if ($LASTEXITCODE) { throw "pip failed" } }
if ($env:OCR -eq "1") { & $py -m pip install -q -r backend\requirements-ocr.txt; if ($LASTEXITCODE) { throw "pip (OCR) failed" } }

Push-Location frontend
if (-not (Test-Path node_modules)) { npm ci; if ($LASTEXITCODE) { throw "npm ci failed" } }
npm run build; if ($LASTEXITCODE) { throw "frontend build failed" }
Pop-Location

& .venv\Scripts\alembic.exe upgrade head
if ($LASTEXITCODE) { throw "migrations failed" }

$ans = Read-Host "Create a user account now? [y/N]"
if ($ans -match '^[Yy]') { & $py scripts\create_user.py }

$ip = (Get-NetIPAddress -AddressFamily IPv4 |
  Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
  Select-Object -First 1).IPAddress
$scheme = "http"
$tls = @()
if ($env:HTTPS -eq "1") {
  if (-not (Test-Path certs\liquidio-cert.pem)) { throw "Missing certs\liquidio-cert.pem (see the comment at the top of this script)" }
  $scheme = "https"
  $tls = @("--ssl-keyfile", "certs\liquidio-key.pem", "--ssl-certfile", "certs\liquidio-cert.pem")
}
Write-Host ""
Write-Host "  This computer:      ${scheme}://localhost:$Port"
if ($ip) { Write-Host "  Phone (same Wi-Fi): ${scheme}://${ip}:$Port" }
Write-Host "  API docs:           ${scheme}://localhost:$Port/docs"
Write-Host "  Ctrl+C to stop`n"
& .venv\Scripts\uvicorn.exe backend.app.main:app --host 0.0.0.0 --port $Port @tls