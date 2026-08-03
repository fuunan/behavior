param(
    [string]$Python = "python",
    [switch]$SkipFrontend
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $root

& $Python deploy/windows/make_icon.py

if (-not $SkipFrontend) {
    Push-Location web
    npm ci
    npm run build
    Pop-Location
}

& $Python -m pip install -e ".[gui]"
& $Python -m pip install --upgrade pyinstaller
& $Python -m PyInstaller --clean --noconfirm deploy/windows/BehaviorApp.spec
Write-Host "Built dist\MouseTrack\MouseTrack.exe"
