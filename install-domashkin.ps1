# Domashkin installer (no git): downloads ZIP from GitHub and installs the skill
# Run: irm https://raw.githubusercontent.com/andrewvk/Domashkin/main/install-domashkin.ps1 | iex
# NOTE: keep this file ASCII-only (no BOM): it is consumed via irm|iex where a BOM breaks parsing

$ErrorActionPreference = "Stop"

$policy = Get-ExecutionPolicy
if ($policy -eq 'Restricted' -or $policy -eq 'AllSigned') {
    Write-Host "ExecutionPolicy = $policy : scripts are blocked." -ForegroundColor Yellow
    Write-Host "Allow local scripts:"
    Write-Host "  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned" -ForegroundColor Cyan
    Write-Host "or run:"
    Write-Host "  powershell -ExecutionPolicy Bypass -File install-domashkin.ps1" -ForegroundColor Cyan
    exit 1
}

$repoZip = "https://github.com/andrewvk/Domashkin/archive/refs/heads/main.zip"

$tmp = Join-Path $env:TEMP "domashkin-install"
Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $tmp | Out-Null

Write-Host "Downloading Domashkin..."
$zip = Join-Path $tmp "domashkin.zip"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Invoke-WebRequest $repoZip -OutFile $zip

Write-Host "Extracting..."
Expand-Archive $zip -DestinationPath $tmp

$src = (Get-ChildItem $tmp -Directory | Where-Object { $_.Name -like "domashkin-*" } | Select-Object -First 1).FullName
& (Join-Path $src "install.ps1")
