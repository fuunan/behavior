# Setup Script
# Usage: powershell -ExecutionPolicy Bypass -File ".\.ai\setup.ps1"

Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  AI Dev Agent Framework - Setup" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""

if (-not (Test-Path ".ai")) { Write-Host "[ERROR] .ai not found" -ForegroundColor Red; exit 1 }

$files = @(
    ".ai/config.yaml",
    ".ai/agents/meta/agent.md",
    ".ai/agents/meta/memory.md",
    ".ai/agents/coder/agent.md",
    ".ai/agents/coder/memory.md",
    ".ai/agents/tester/agent.md",
    ".ai/agents/tester/memory.md",
    ".ai/rules/00-constitution.mdc",
    ".ai/versions/CURRENT.md",
    ".ai/reports/TEST_REPORT.md"
)

$missing = @()
foreach ($f in $files) { if (-not (Test-Path $f)) { $missing += $f } }
if ($missing.Count -gt 0) { Write-Host "[ERROR] Missing: $($missing -join ', ')" -ForegroundColor Red; exit 1 }

Write-Host "[OK] All $($files.Count) files present" -ForegroundColor Green

# Summary
Write-Host ""
Write-Host "  meta:   agent.md + memory.md (you)" -ForegroundColor White
Write-Host "  coder:  agent.md + memory.md" -ForegroundColor White
Write-Host "  tester: agent.md + memory.md" -ForegroundColor White
Write-Host ""

try {
    $content = Get-Content ".ai/agents/meta/agent.md" -Raw
    Set-Clipboard -Value $content
    Write-Host "[OK] Meta-Agent prompt copied to clipboard!" -ForegroundColor Green
} catch {
    Write-Host "[WARN] Copy failed. Open: .ai/agents/meta/agent.md" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "========================================" -ForegroundColor Cyan
Write-Host "  How to start" -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "1. Open a NEW session in Trae IDE" -ForegroundColor White
Write-Host "2. Paste (Ctrl+V)" -ForegroundColor White
Write-Host "3. Say what you want to build" -ForegroundColor Yellow
Write-Host ""
Write-Host "Done!" -ForegroundColor Green
