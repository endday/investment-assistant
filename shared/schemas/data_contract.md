# Shared Schemas

## fund_metrics_daily
- fund_code: string
- fund_name: string
- fund_type: string
- run_date: date
- ret_1y: float
- ret_3y: float
- ret_5y: float
- ret_since_inception: float
- scale_billion: float
- source: string
- fetch_status: string

## stock_quotes_daily
- symbol: string
- stock_name: string
- run_date: date
- close_price: float
- pct_change: float
- volume: float
- source: string
- fetch_status: string

## fetch_failures
- failure_id: string
- asset_type: string (`fund` | `stock`)
- symbol: string
- run_date: date
- stage: string
- error_message: string
- resolved: bool
- retry_count: int
- last_retry_at: timestamp
- created_at: timestamp

## reports/daily/<date>/quality_report.json
- config: run metadata (`run_date`, `fund_type`, `min_scale`, `limit`, ...)
- report.status: `ok` | `degraded` | `failed`
- report.fund/stock: coverage, missing_rate, anomaly_rate, unresolved_failures

## reports/daily/<date>/fund_candidates.csv and stock_candidates.csv
- score_total: final weighted score
- contrib_<factor>: factor contribution score used to explain `score_total`
  - fund examples: `contrib_ret_1y`, `contrib_ret_3y`, `contrib_ret_5y`, `contrib_ret_since_inception`
  - stock examples: `contrib_pct_change`, `contrib_volume`

## reports/daily/<date>/summary.md
- Top entries include score and factor contribution breakdown (`contrib: factor=value, ...`)

## reports/daily/<date>/fund_factor_contributions.csv and stock_factor_contributions.csv
- Top-N candidates with the same contribution columns for explainability export
