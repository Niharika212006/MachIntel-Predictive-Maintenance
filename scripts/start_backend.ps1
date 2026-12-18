<#
.SYNOPSIS
    Start the MachIntel FastAPI backend (bound to 127.0.0.1:8000 by default).
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = "$Root\.venv\Scripts\python.exe"

Push-Location $Root
try {
    & $Py -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
} finally {
    Pop-Location
}
