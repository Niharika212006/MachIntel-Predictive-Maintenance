<#
.SYNOPSIS
    Execute all Python (pytest + ruff) and C# (MSTest) automated tests.
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = "$Root\.venv\Scripts\python.exe"

Push-Location $Root
try {
    Write-Host "=== Running Ruff Linter ===" -ForegroundColor Cyan
    & $Py -m ruff check backend ml scripts --select E9,F63,F7,F82

    Write-Host "=== Running Python Unit & Integration Tests ===" -ForegroundColor Cyan
    & $Py -m pytest backend\tests -v

    $dotnet = Get-Command dotnet -ErrorAction SilentlyContinue
    $dotnetExe = if ($dotnet) { $dotnet.Source } else { "$env:LOCALAPPDATA\Microsoft\dotnet\dotnet.exe" }
    if (Test-Path $dotnetExe) {
        Write-Host "=== Running C# MSTest Suite ===" -ForegroundColor Cyan
        & $dotnetExe test desktop\MachIntel.Tests\MachIntel.Tests.csproj --no-restore -p:UseSharedCompilation=false -m:1 --verbosity minimal
    } else {
        Write-Warning ".NET SDK not found; skipping C# tests."
    }
} finally {
    Pop-Location
}
