from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from datetime import date
from pathlib import Path
from typing import Callable

import pandas as pd
import structlog

from data_pipeline.config import DEFAULT_FUND_COMPARE_COLUMN_MAP, PipelineConfig
from data_pipeline.storage.parquet_store import ParquetStore
from data_pipeline.storage.warehouse import Warehouse, classify_error_message
from data_pipeline.tasks.common import FetchResult, RateLimiter
from data_pipeline.tasks.fund_tasks import fetch_fund_metrics
from data_pipeline.tasks.stock_tasks import fetch_stock_quotes

log = structlog.get_logger(__name__)


def _serialize_config(config: PipelineConfig) -> dict:
    return {
        "run_date": config.run_date.isoformat(),
        "fund_type": config.fund_type,
        "min_scale": config.min_scale,
        "enrich_details": config.enrich_details,
        "ret_1y_min": config.ret_1y_min,
        "ret_3y_min": config.ret_3y_min,
        "ret_5y_min": config.ret_5y_min,
        "limit": config.limit,
        "workers": config.workers,
        "request_interval": config.request_interval,
        "request_jitter": config.request_jitter,
        "base_dir": str(config.base_dir),
        "fund_compare_column_map": config.fund_compare_column_map,
    }


def run_daily_pipeline(config: PipelineConfig) -> dict:
    run_date = config.run_date.isoformat()
    log.info("daily_pipeline_start", run_date=run_date, fund_type=config.fund_type)

    store = ParquetStore(config.base_dir)
    warehouse = Warehouse(config.warehouse_path)
    warehouse.init_tables()

    run_date_str = str(config.run_date)
    rate_limiter = RateLimiter() if config.workers > 1 else None

    def _fetch_fund() -> FetchResult:
        return fetch_fund_metrics(
            run_date=config.run_date,
            fund_type=config.fund_type,
            min_scale=config.min_scale,
            enrich_details=config.enrich_details,
            ret_1y_min=config.ret_1y_min,
            ret_3y_min=config.ret_3y_min,
            ret_5y_min=config.ret_5y_min,
            limit=config.limit,
            workers=config.workers,
            request_interval=config.request_interval,
            request_jitter=config.request_jitter,
            rate_limiter=rate_limiter,
        )

    def _fetch_stock() -> FetchResult:
        return fetch_stock_quotes(
            run_date=config.run_date,
            limit=config.limit,
            request_interval=config.request_interval,
            request_jitter=config.request_jitter,
            rate_limiter=rate_limiter,
        )

    if config.workers <= 1:
        fund_result = _run_with_isolation(
            task_name="fund_fetch",
            stage="fund_pipeline",
            asset_type="fund",
            symbol=config.fund_type,
            run_date=run_date_str,
            action=_fetch_fund,
        )
        stock_result = _run_with_isolation(
            task_name="stock_fetch",
            stage="stock_pipeline",
            asset_type="stock",
            symbol="A_SHARE",
            run_date=run_date_str,
            action=_fetch_stock,
        )
    else:
        fund_result = FetchResult(pd.DataFrame(), pd.DataFrame())
        stock_result = FetchResult(pd.DataFrame(), pd.DataFrame())
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = {
                executor.submit(_fetch_fund): ("fund_fetch", "fund_pipeline", "fund", config.fund_type),
                executor.submit(_fetch_stock): ("stock_fetch", "stock_pipeline", "stock", "A_SHARE"),
            }
            for future in as_completed(futures):
                task_name, stage, asset_type, symbol = futures[future]
                try:
                    result = future.result()
                except Exception as exc:  # noqa: BLE001
                    log.exception("pipeline_task_failed", task=task_name, error=str(exc))
                    result = FetchResult(
                        pd.DataFrame(),
                        _build_failure_frame(
                            asset_type=asset_type,
                            symbol=symbol,
                            run_date=run_date_str,
                            stage=stage,
                            error_message=str(exc),
                        ),
                    )

                if asset_type == "fund":
                    fund_result = result
                else:
                    stock_result = result

    log.info("fund_fetch_complete", rows=len(fund_result.frame), failures=len(fund_result.failures))
    log.info("stock_fetch_complete", rows=len(stock_result.frame), failures=len(stock_result.failures))

    if not fund_result.frame.empty:
        store.write(fund_result.frame, layer="raw", dataset="fund_metrics", run_date=run_date)
        store.write(fund_result.frame, layer="curated", dataset="fund_metrics", run_date=run_date)
        warehouse.replace_table_from_frame("fund_metrics_daily", fund_result.frame)
        _export_fund_compare_sheet(
            fund_result.frame,
            run_date=run_date,
            fund_type=config.fund_type,
            column_map=config.fund_compare_column_map,
        )

    if not stock_result.frame.empty:
        store.write(stock_result.frame, layer="raw", dataset="stock_quotes", run_date=run_date)
        store.write(stock_result.frame, layer="curated", dataset="stock_quotes", run_date=run_date)
        warehouse.replace_table_from_frame("stock_quotes_daily", stock_result.frame)

    failures: list[pd.DataFrame] = []
    if not fund_result.failures.empty:
        failures.append(fund_result.failures)
    if not stock_result.failures.empty:
        failures.append(stock_result.failures)

    if failures:
        failure_df = pd.concat(failures, ignore_index=True)
        warehouse.append_failures(failure_df)
    else:
        failure_df = pd.DataFrame(
            columns=["asset_type", "symbol", "run_date", "stage", "error_message", "error_type"]
        )

    ingest_summary = {
        "fund_rows": len(fund_result.frame),
        "stock_rows": len(stock_result.frame),
        "new_failures": len(failure_df),
    }

    report_dir = Path("reports") / "daily" / run_date
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "fetch_report.json").write_text(
        json.dumps({"config": _serialize_config(config), "report": ingest_summary}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    log.info("daily_pipeline_complete", **ingest_summary)
    return ingest_summary


def default_config_for_today() -> PipelineConfig:
    return PipelineConfig(run_date=date.today())


def _run_with_isolation(
    *,
    task_name: str,
    stage: str,
    asset_type: str,
    symbol: str,
    run_date: str,
    action: Callable[[], FetchResult],
) -> FetchResult:
    try:
        return action()
    except Exception as exc:  # noqa: BLE001
        log.exception("pipeline_task_failed", task=task_name, error=str(exc))
        return FetchResult(
            pd.DataFrame(),
            _build_failure_frame(
                asset_type=asset_type,
                symbol=symbol,
                run_date=run_date,
                stage=stage,
                error_message=str(exc),
            ),
        )


def _build_failure_frame(
    *,
    asset_type: str,
    symbol: str,
    run_date: str,
    stage: str,
    error_message: str,
) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "asset_type": asset_type,
                "symbol": symbol,
                "run_date": run_date,
                "stage": stage,
                "error_message": error_message,
                "error_type": classify_error_message(error_message).value,
            }
        ]
    )


def _export_fund_compare_sheet(
    frame: pd.DataFrame,
    run_date: str,
    fund_type: str,
    column_map: dict[str, str] | None = None,
) -> None:
    mapping = column_map or dict(DEFAULT_FUND_COMPARE_COLUMN_MAP)
    keep_cols = [c for c in mapping if c in frame.columns]
    export_df = frame[keep_cols].rename(columns=mapping)
    date_tag = run_date.replace("-", "")
    output_path = Path("data") / f"{fund_type}基金比较数据_{date_tag}.xlsx"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    export_df.to_excel(output_path, index=False)
