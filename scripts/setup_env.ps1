<#
.SYNOPSIS
    Set up Python virtual environment, install pinned dependencies, acquire dataset, and restore .NET packages.
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "=== MachIntel Environment Setup ===" -ForegroundColor Cyan

if (-not (Test-Path "$Root\.venv\Scripts\python.exe")) {
    python -m venv "$Root\.venv"
}

& "$Root\.venv\Scripts\python.exe" -m pip install --upgrade pip
& "$Root\.venv\Scripts\pip.exe" install -r "$Root\backend\requirements.txt"

if (-not (Test-Path "$Root\data\raw\ai4i2020.csv")) {
    & "$Root\.venv\Scripts\python.exe" "$Root\scripts\acquire_dataset.py"
}

$dotnet = Get-Command dotnet -ErrorAction SilentlyContinue
$dotnetExe = if ($dotnet) { $dotnet.Source } else { "$env:LOCALAPPDATA\Microsoft\dotnet\dotnet.exe" }
if (Test-Path $dotnetExe) {
    & $dotnetExe restore "$Root\desktop\MachIntel.sln"
} else {
    Write-Warning ".NET SDK not found. Install .NET 10 SDK to build the C# WinForms desktop app."
}

Write-Host "Environment setup complete." -ForegroundColor Green
