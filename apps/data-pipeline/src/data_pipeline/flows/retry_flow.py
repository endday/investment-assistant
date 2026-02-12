from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import structlog

from data_pipeline.config import PipelineConfig
from data_pipeline.storage.parquet_store import ParquetStore
from data_pipeline.storage.warehouse import ErrorType, Warehouse
from data_pipeline.tasks.fund_tasks import fetch_fund_metrics
from data_pipeline.tasks.stock_tasks import fetch_stock_quotes

log = structlog.get_logger(__name__)


@dataclass(slots=True)
class RetrySummary:
    run_date: str
    pending: int
    resolved: int
    retried_failed: int
    retry_hit_count: int
    recovered_count: int
    remaining_unresolved_count: int
    stage_breakdown: dict[str, dict[str, int]]
    unresolved_total: int

    def to_dict(self) -> dict:
        return {
            "run_date": self.run_date,
            "pending": self.pending,
            "resolved": self.resolved,
            "retried_failed": self.retried_failed,
            "retry_hit_count": self.retry_hit_count,
            "recovered_count": self.recovered_count,
            "remaining_unresolved_count": self.remaining_unresolved_count,
            "stage_breakdown": self.stage_breakdown,
            "unresolved_total": self.unresolved_total,
        }


def _failure_ids(frame: pd.DataFrame) -> list[str]:
    if frame.empty:
        return []
    return [v for v in frame["failure_id"].dropna().astype(str).tolist() if v]


def _count_by_stage(ids: list[str], id_stage: dict[str, str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for fid in ids:
        stage = id_stage.get(fid)
        if stage is None:
            continue
        out[stage] = out.get(stage, 0) + 1
    return out


def _build_stage_breakdown(
    pending_by_stage: dict[str, int],
    resolved_by_stage: dict[str, int],
    failed_by_stage: dict[str, int],
) -> dict[str, dict[str, int]]:
    stages = set(pending_by_stage) | set(resolved_by_stage) | set(failed_by_stage)
    result: dict[str, dict[str, int]] = {}
    for stage in sorted(stages):
        hit = int(pending_by_stage.get(stage, 0))
        recovered = int(resolved_by_stage.get(stage, 0))
        unresolved = int(failed_by_stage.get(stage, 0))
        result[stage] = {
            "retry_hit_count": hit,
            "recovered_count": recovered,
            "remaining_unresolved_count": unresolved,
        }
    return result


def run_retry_failures(
    config: PipelineConfig,
    max_items: int = 200,
    retry_error_types: list[ErrorType] | None = None,
) -> dict:
    run_date = config.run_date.isoformat()
    log.info(
        "retry_flow_start",
        run_date=run_date,
        max_items=max_items,
        retry_error_types=[item.value for item in retry_error_types] if retry_error_types else None,
    )

    store = ParquetStore(config.base_dir)
    warehouse = Warehouse(config.warehouse_path)
    warehouse.init_tables()
    warehouse.ensure_failure_ids()

    pending = warehouse.fetch_pending_failures(
        run_date=run_date,
        limit=max_items,
        error_types=retry_error_types,
    )
    if pending.empty:
        log.info("retry_flow_complete", status="no_pending_failures")
        return RetrySummary(
            run_date=run_date,
            pending=0,
            resolved=0,
            retried_failed=0,
            retry_hit_count=0,
            recovered_count=0,
            remaining_unresolved_count=0,
            stage_breakdown={},
            unresolved_total=0,
        ).to_dict()

    resolved_ids: list[str] = []
    failed_ids: list[str] = []
    pending_ids = _failure_ids(pending)
    id_stage = {
        str(row.failure_id): str(row.stage)
        for row in pending.itertuples(index=False)
        if getattr(row, "failure_id", None) is not None and getattr(row, "stage", None) is not None
    }
    pending_by_stage = pending["stage"].astype(str).value_counts().to_dict()
    log.info("retry_pending_found", pending_count=len(pending_ids), stages=list(pending_by_stage.keys()))

    for asset_type, group in pending.groupby("asset_type"):
        ids = _failure_ids(group)
        if not ids:
            continue

        log.info("retry_asset_type", asset_type=asset_type, count=len(ids))
        success = False
        if asset_type == "stock":
            stock_result = fetch_stock_quotes(
                run_date=config.run_date,
                limit=config.limit,
                request_interval=config.request_interval,
                request_jitter=config.request_jitter,
            )
            if not stock_result.frame.empty:
                store.write(stock_result.frame, layer="raw", dataset="stock_quotes", run_date=run_date)
                store.write(stock_result.frame, layer="curated", dataset="stock_quotes", run_date=run_date)
                warehouse.replace_table_from_frame("stock_quotes_daily", stock_result.frame)
                success = True
        elif asset_type == "fund":
            # Retry each fund_type symbol once; symbols for fund_rank stage are fund types.
            success = True
            for symbol in group["symbol"].dropna().astype(str).unique():
                fund_result = fetch_fund_metrics(
                    run_date=config.run_date,
                    fund_type=symbol if symbol else config.fund_type,
                    min_scale=config.min_scale,
                    enrich_details=config.enrich_details,
                    ret_1y_min=config.ret_1y_min,
                    ret_3y_min=config.ret_3y_min,
                    ret_5y_min=config.ret_5y_min,
                    limit=config.limit,
                    workers=config.workers,
                    request_interval=config.request_interval,
                    request_jitter=config.request_jitter,
                )
                if fund_result.frame.empty:
                    success = False
                    break
                store.write(fund_result.frame, layer="raw", dataset="fund_metrics", run_date=run_date)
                store.write(fund_result.frame, layer="curated", dataset="fund_metrics", run_date=run_date)
                warehouse.replace_table_from_frame("fund_metrics_daily", fund_result.frame)

        if success:
            resolved_ids.extend(ids)
            log.info("retry_asset_resolved", asset_type=asset_type, count=len(ids))
        else:
            failed_ids.extend(ids)
            log.warning("retry_asset_failed", asset_type=asset_type, count=len(ids))

    warehouse.mark_failures_resolved(resolved_ids)
    warehouse.increase_retry_count(failed_ids)
    unresolved_counts = warehouse.unresolved_failure_counts(run_date)
    unresolved_total = int(unresolved_counts.get("fund", 0) + unresolved_counts.get("stock", 0))
    resolved_by_stage = _count_by_stage(resolved_ids, id_stage)
    failed_by_stage = _count_by_stage(failed_ids, id_stage)
    stage_breakdown = _build_stage_breakdown(pending_by_stage, resolved_by_stage, failed_by_stage)

    summary = RetrySummary(
        run_date=run_date,
        pending=len(pending),
        resolved=len(resolved_ids),
        retried_failed=len(failed_ids),
        retry_hit_count=len(pending_ids),
        recovered_count=len(resolved_ids),
        remaining_unresolved_count=len(failed_ids),
        stage_breakdown=stage_breakdown,
        unresolved_total=unresolved_total,
    ).to_dict()

    log.info(
        "retry_flow_complete",
        pending=len(pending),
        resolved=len(resolved_ids),
        failed=len(failed_ids),
        unresolved_total=unresolved_total,
    )
    return summary
