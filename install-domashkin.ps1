# Установка Domashkin без git: скачивает ZIP с GitHub и ставит скилл
# Запуск: irm https://raw.githubusercontent.com/andrewvk/Domashkin/main/install-domashkin.ps1 | iex

$ErrorActionPreference = "Stop"

# При запуске через iex ExecutionPolicy уже обойдена, но при запуске файлом нужна проверка
$policy = Get-ExecutionPolicy
if ($policy -eq 'Restricted' -or $policy -eq 'AllSigned') {
    Write-Host "ExecutionPolicy = $policy : скрипты запрещены." -ForegroundColor Yellow
    Write-Host "Разрешите локальные скрипты командой:"
    Write-Host "  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned" -ForegroundColor Cyan
    Write-Host "или запустите установку так:"
    Write-Host "  powershell -ExecutionPolicy Bypass -File install-domashkin.ps1" -ForegroundColor Cyan
    exit 1
}

$repoZip = "https://github.com/andrewvk/Domashkin/archive/refs/heads/main.zip"

$tmp = Join-Path $env:TEMP "domashkin-install"
Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $tmp | Out-Null

Write-Host "Скачиваю Domashkin..."
$zip = Join-Path $tmp "domashkin.zip"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Invoke-WebRequest $repoZip -OutFile $zip

Write-Host "Распаковываю..."
Expand-Archive $zip -DestinationPath $tmp

$src = (Get-ChildItem $tmp -Directory | Where-Object { $_.Name -like "domashkin-*" } | Select-Object -First 1).FullName
& (Join-Path $src "install.ps1")
