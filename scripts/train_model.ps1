<#
.SYNOPSIS
    Run EDA and train the versioned MachIntel ML model artifact.
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = "$Root\.venv\Scripts\python.exe"

if (-not (Test-Path "$Root\data\raw\ai4i2020.csv")) {
    & $Py "$Root\scripts\acquire_dataset.py"
}

Write-Host "Running Exploratory Data Analysis..." -ForegroundColor Cyan
& $Py "$Root\ml\evaluation\run_eda.py"

Write-Host "Training and evaluating ML pipeline..." -ForegroundColor Cyan
& $Py "$Root\ml\training\train_pipeline.py"

Write-Host "Training complete. Artifacts saved in ml\artifacts." -ForegroundColor Green
