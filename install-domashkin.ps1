# Domashkin installer with incremental updates (no git required)
# Run: irm https://raw.githubusercontent.com/andrewvk/Domashkin/main/install-domashkin.ps1 | iex
# NOTE: keep this file ASCII-only (no BOM): it is consumed via irm|iex where a BOM breaks parsing
#
# First run: full ZIP install. Later runs: download only files changed since
# the last installed commit (GitHub compare API), then update the marker.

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

$repo = "andrewvk/Domashkin"
$branch = "main"
$dest = Join-Path $env:USERPROFILE ".config\opencode\skills\domashkin"
$marker = Join-Path $dest ".domashkin-rev"
# only these repo paths are installed (mapping: homework-skill/* -> dest root, textbooks/* -> dest/textbooks)
$installedPrefixes = @("homework-skill/", "textbooks/")

function Get-HeadSha {
    $h = @{ "User-Agent" = "domashkin-installer" }
    (Invoke-RestMethod "https://api.github.com/repos/$repo/commits/$branch" -Headers $h).sha
}

function Map-DestPath([string]$filename) {
    foreach ($p in $installedPrefixes) {
        if ($filename.StartsWith($p)) {
            $rel = $filename.Substring($p.Length)
            if ($p -eq "homework-skill/") { return (Join-Path $dest $rel) }
            return (Join-Path $dest $rel)
        }
    }
    return $null
}

function Full-Install([string]$sha) {
    Write-Host "Full install from ZIP..."
    $repoZip = "https://github.com/$repo/archive/refs/heads/$branch.zip"
    $tmp = Join-Path $env:TEMP "domashkin-install"
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    $zip = Join-Path $tmp "domashkin.zip"
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Invoke-WebRequest $repoZip -OutFile $zip
    Write-Host "Extracting..."
    Expand-Archive $zip -DestinationPath $tmp
    $src = (Get-ChildItem $tmp -Directory | Where-Object { $_.Name -like "domashkin-*" } | Select-Object -First 1).FullName
    $env:DOMASHKIN_SKIP_POLICY = "1"
    & (Join-Path $src "install.ps1")
    Remove-Item Env:DOMASHKIN_SKIP_POLICY -ErrorAction SilentlyContinue
    if (-not (Test-Path (Join-Path $dest "SKILL.md"))) { throw "install.ps1 failed" }
    New-Item -ItemType Directory -Force -Path $dest | Out-Null
    Set-Content -Path $marker -Value $sha -NoNewline
    Write-Host "Installed revision $sha"
}

function Incremental-Update([string]$base, [string]$head) {
    $h = @{ "User-Agent" = "domashkin-installer" }
    $cmp = Invoke-RestMethod "https://api.github.com/repos/$repo/compare/$base...$head" -Headers $h
    if ($cmp.status -eq "identical") { Write-Host "Already up to date ($head)"; return }
    $files = @($cmp.files)
    if ($null -eq $cmp.files -or $files.Count -eq 0) { throw "empty compare result" }
    $changed = 0
    foreach ($f in $files) {
        $target = Map-DestPath $f.filename
        if ($null -eq $target) { continue }
        if ($f.status -eq "removed") {
            if (Test-Path $target) { Remove-Item $target -Force }
            Write-Host ("  - removed: " + $f.filename)
            $changed++
            continue
        }
        $dir = Split-Path $target -Parent
        if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest $f.raw_url -OutFile $target
        Write-Host ("  * updated: " + $f.filename)
        $changed++
    }
    Set-Content -Path $marker -Value $head -NoNewline
    if ($changed -eq 0) {
        Write-Host "No installed files changed (only repo-internal updates). Marker refreshed."
    } else {
        Write-Host "Updated $changed file(s) -> revision $head"
    }
}

$sha = Get-HeadSha
Write-Host "Latest revision: $sha"

$didIncremental = $false
if (Test-Path $marker) {
    $base = (Get-Content $marker -Raw).Trim()
    if ($base -eq $sha) {
        Write-Host "Already up to date ($sha)"
        exit 0
    }
    try {
        Incremental-Update $base $sha
        $didIncremental = $true
    } catch {
        Write-Host ("Incremental update failed (" + $_.Exception.Message + "), falling back to full install") -ForegroundColor Yellow
    }
}

if (-not $didIncremental) {
    Full-Install $sha
}

Write-Host "Done. Restart opencode if it is running."
