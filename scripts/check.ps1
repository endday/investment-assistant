$ErrorActionPreference = "Stop"

function Invoke-Checked {
    param(
        [string]$Title,
        [string]$Command
    )
    Write-Host "==> $Title"
    Invoke-Expression $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$Title failed with exit code $LASTEXITCODE"
    }
}

Invoke-Checked "Ruff lint" "python -m ruff check main.py apps/data-pipeline/src apps/analysis-engine/src tests"

Invoke-Checked "Ruff format check (new tests)" "python -m ruff format --check tests/test_fund_tasks.py tests/test_stock_tasks.py tests/test_warehouse.py tests/test_cli_validation.py tests/test_retry_flow.py"

Invoke-Checked "Mypy" "python -m mypy"

Invoke-Checked "Unit tests" "python -m unittest discover -s tests -p `"test_*.py`""

Invoke-Checked "Compile check" "python -m compileall main.py apps/data-pipeline/src apps/analysis-engine/src"

Write-Host "All checks passed."
