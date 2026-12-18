<#
.SYNOPSIS
    Build and publish the native C# Windows Forms desktop executable.
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$dotnet = Get-Command dotnet -ErrorAction SilentlyContinue
$dotnetExe = if ($dotnet) { $dotnet.Source } else { "$env:LOCALAPPDATA\Microsoft\dotnet\dotnet.exe" }

if (-not (Test-Path $dotnetExe)) {
    throw ".NET SDK not found on PATH or at $env:LOCALAPPDATA\Microsoft\dotnet\dotnet.exe"
}

& $dotnetExe publish "$Root\desktop\MachIntel.WinForms\MachIntel.WinForms.csproj" `
    -c Release -o "$Root\desktop\publish" --no-restore -p:UseSharedCompilation=false -m:1

Write-Host "Published executable: $Root\desktop\publish\MachIntel.exe" -ForegroundColor Green
