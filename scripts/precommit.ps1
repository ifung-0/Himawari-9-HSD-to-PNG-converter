# scripts/precommit.ps1 — Run before every commit on test-4/main.
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\precommit.ps1
#         or: .\scripts\precommit.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

Write-Host "`n=== 1/3  py_compile (syntax check) ===" -ForegroundColor Cyan
python -m py_compile "$root\himawari_lowram_processor.py"
if ($LASTEXITCODE -ne 0) { Write-Host "FAIL: himawari_lowram_processor.py"; exit 1 }
python -m py_compile "$root\himawari_lowram_simple.py"
if ($LASTEXITCODE -ne 0) { Write-Host "FAIL: himawari_lowram_simple.py"; exit 1 }
python -m py_compile "$root\himawari_cli.py"
if ($LASTEXITCODE -ne 0) { Write-Host "FAIL: himawari_cli.py"; exit 1 }
python -m py_compile "$root\himawari_tui.py"
if ($LASTEXITCODE -ne 0) { Write-Host "FAIL: himawari_tui.py"; exit 1 }
Write-Host "  OK" -ForegroundColor Green

Write-Host "`n=== 2/3  pytest (flat-budget + TUI + Simple GUI creation) ===" -ForegroundColor Cyan
python -m pytest "$root\tests\test_flat_budget.py" "$root\tests\test_tui_fixes.py" "$root\tests\test_simple_gui_creation.py" -q
if ($LASTEXITCODE -ne 0) { Write-Host "FAIL: pytest"; exit 1 }
Write-Host "  OK" -ForegroundColor Green

Write-Host "`n=== 3/3  smoke_entry_points ===" -ForegroundColor Cyan
python "$root\scripts\smoke_entry_points.py"
if ($LASTEXITCODE -ne 0) { Write-Host "FAIL: smoke_entry_points.py"; exit 1 }
Write-Host "  OK" -ForegroundColor Green

Write-Host "`nAll pre-commit checks passed.`n" -ForegroundColor Green
exit 0
