from __future__ import annotations

import json
from pathlib import Path

import structlog

from data_pipeline.config import PipelineConfig
from data_pipeline.quality.check_data_health import QualityThresholds, check_data_health
from data_pipeline.storage.warehouse import Warehouse

log = structlog.get_logger(__name__)


def run_quality_gate(
    config: PipelineConfig,
    thresholds: QualityThresholds | None = None,
    write_report: bool = True,
) -> dict:
    run_date = config.run_date.isoformat()
    log.info("quality_gate_start", run_date=run_date)

    warehouse = Warehouse(config.warehouse_path)
    warehouse.init_tables()

    fund_df = warehouse.load_table_for_date("fund_metrics_daily", run_date)
    stock_df = warehouse.load_table_for_date("stock_quotes_daily", run_date)
    unresolved = warehouse.unresolved_failure_counts(run_date)

    log.info(
        "quality_data_loaded",
        fund_rows=len(fund_df),
        stock_rows=len(stock_df),
        unresolved_fund=unresolved.get("fund", 0),
        unresolved_stock=unresolved.get("stock", 0),
    )

    report = check_data_health(
        fund_df=fund_df,
        stock_df=stock_df,
        unresolved_fund_failures=unresolved.get("fund", 0),
        unresolved_stock_failures=unresolved.get("stock", 0),
        thresholds=thresholds,
    )

    if write_report:
        report_dir = Path("reports") / "daily" / run_date
        report_dir.mkdir(parents=True, exist_ok=True)
        output = {
            "config": {
                "run_date": run_date,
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
            },
            "report": report,
        }
        (report_dir / "quality_report.json").write_text(
            json.dumps(output, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    status = report.get("status", "unknown")
    log.info(
        "quality_gate_complete",
        status=status,
        fund_status=report.get("fund", {}).get("status"),
        stock_status=report.get("stock", {}).get("status"),
    )
    return report
