# Fund AI Picker TODO (Level-based)

> Delivery strategy: incremental by production readiness.

## L1 - Runnable MVP
- [x] Monorepo skeleton (`apps/data-pipeline`, `apps/analysis-engine`, `shared/schemas`)
- [x] `fetch` command for fund + stock ingestion
- [x] `analyze` command for scoring and daily candidates
- [x] Base outputs: parquet + duckdb + daily csv/summary

## L2 - Recoverable Ingestion
- [x] Failure table with retry state (`failure_id`, `resolved`, `retry_count`, `last_retry_at`)
- [x] `retry` command for unresolved failures
- [x] Retry status updates persisted to warehouse

## L3 - Quality Gate
- [x] Independent quality module: `quality/check_data_health.py`
- [x] `quality` command for daily health checks
- [x] Quality report with coverage/missing/anomaly and status (`ok/degraded/failed`)
- [x] `run-daily` upgraded to `fetch -> retry -> quality -> analyze`

## L4 - Unattended Operation
- [x] Prefect flow entrypoint (`flows/prefect_flow.py`)
- [x] Windows schedule script (`scripts/schedule_daily.ps1`)
- [x] Daily run metadata (`reports/daily/<date>/run_metadata.json`)
- [x] Structured runtime log stream (`logs/<date>/run.jsonl`)

## L5 - Robust Analytics
- [x] Configurable scoring profiles (`conf/profiles.yaml`)
- [x] Score stability tests (`tests/test_scoring.py`)
- [x] Schema validation tests for warehouse contracts
- [ ] Explainable factor contribution output in report

## Current Focus
1. Add explainable factor contribution output in analysis reports.
2. Expand tests for `analysis_engine.config.py` and `analysis_engine.scoring.py`.
3. Keep coverage >= 85% while adding explainability fields.
