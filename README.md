# Fund AI Picker

Monorepo for a personal investment decision assistant.

## What this repo contains

- `apps/data-pipeline`: unattended fund+stock ingestion using AKShare, with local Parquet and DuckDB.
- `apps/analysis-engine`: scoring, screening and daily candidate report generation.
- `shared/schemas`: shared schema definitions for cross-app consistency.

## Architecture and phased implementation

- `docs/ARCHITECTURE_PHASE_PLAN.md`
- `TODO.md` (L1-L5 execution status)

## Config-first usage (recommended)

Default config file:
- `conf/pipeline.yaml`

CLI arguments always override config values.

Example:

```bash
python main.py fetch --config conf/pipeline.yaml --date 2026-02-11
python main.py retry --config conf/pipeline.yaml --date 2026-02-11
python main.py quality --config conf/pipeline.yaml --date 2026-02-11
python main.py analyze --date 2026-02-11 --top 20
```

Run full pipeline:

```bash
python main.py run-daily --config conf/pipeline.yaml --date 2026-02-11 --top 20
```

## Prefect orchestration

```bash
python apps/data-pipeline/src/data_pipeline/flows/prefect_flow.py
```

## Windows scheduling

```powershell
powershell -ExecutionPolicy Bypass -File scripts/schedule_daily.ps1 -RunTime 01:00
```

## Output artifacts

- `data/raw/...` raw parquet datasets
- `data/curated/...` normalized parquet datasets
- `data/warehouse/fund_picker.duckdb` warehouse
- `reports/daily/<date>/fetch_report.json`
- `reports/daily/<date>/quality_report.json`
- `reports/daily/<date>/run_metadata.json`
- `reports/daily/<date>/fund_candidates.csv`
- `reports/daily/<date>/stock_candidates.csv`
- `reports/daily/<date>/summary.md`

## Tests

```bash
python -m pytest tests/ -v
python -m compileall main.py apps/data-pipeline/src apps/analysis-engine/src
```
