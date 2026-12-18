<#
.SYNOPSIS
    Single-command startup workflow for MachIntel (Backend + Web Dashboard + WinForms Desktop App).
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = "$Root\.venv\Scripts\python.exe"
$Exe = "$Root\desktop\publish\MachIntel.exe"

if (-not (Test-Path "$Root\ml\artifacts\machintel_model_v1.joblib")) {
    Write-Host "Model artifact missing; running training pipeline first..." -ForegroundColor Yellow
    & "$PSScriptRoot\train_model.ps1"
}

if (-not (Test-Path $Exe)) {
    Write-Host "Desktop executable missing; publishing WinForms app..." -ForegroundColor Yellow
    & "$PSScriptRoot\build_desktop.ps1"
}

Write-Host "Starting MachIntel FastAPI backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
$backendProc = Start-Process -FilePath $Py -ArgumentList "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory $Root -PassThru

$ready = $false
for ($i = 0; $i -lt 20; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 2
        if ($resp.status -eq "ok") {
            $ready = $true
            break
        }
    } catch {}
}

if (-not $ready) {
    Write-Warning "Backend did not respond to /health within 10 seconds."
} else {
    Write-Host "Backend ready! Opening dashboard and launching MachIntel Desktop App..." -ForegroundColor Green
    Start-Process "http://127.0.0.1:8000/"
    Start-Process -FilePath $Exe -WorkingDirectory "$Root\desktop\publish"
}
