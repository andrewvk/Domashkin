# Установка скилла Domashkin для opencode
# Копирует скилл и учебники в ~/.config/opencode/skills/domashkin

$ErrorActionPreference = "Stop"

# Проверка ExecutionPolicy (кроме случая запуска из установщика)
if (-not $env:DOMASHKIN_SKIP_POLICY) {
    $policy = Get-ExecutionPolicy
    if ($policy -eq 'Restricted' -or $policy -eq 'AllSigned') {
        Write-Host "ExecutionPolicy = $policy : скрипты запрещены." -ForegroundColor Yellow
        Write-Host "Разрешите локальные скрипты командой:"
        Write-Host "  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned" -ForegroundColor Cyan
        Write-Host "или запустите установку так:"
        Write-Host "  powershell -ExecutionPolicy Bypass -File install.ps1" -ForegroundColor Cyan
        exit 1
    }
}

$src = $PSScriptRoot
$dest = Join-Path $env:USERPROFILE ".config\opencode\skills\domashkin"

if (-not (Test-Path "$src\homework-skill\SKILL.md")) {
    Write-Error "Не найден homework-skill\SKILL.md рядом с install.ps1"
    exit 1
}

New-Item -ItemType Directory -Force -Path $dest | Out-Null

Copy-Item -Path "$src\homework-skill\*" -Destination $dest -Recurse -Force
Copy-Item -Path "$src\textbooks" -Destination $dest -Recurse -Force

Write-Host "Готово! Скилл установлен в: $dest"
Write-Host "Перезапусти opencode и спроси: 'помоги с домашкой по математике'"
exit 0
