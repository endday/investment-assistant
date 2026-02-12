from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from typing import Any

import akshare as ak
import pandas as pd

from data_pipeline.storage.warehouse import classify_error_message
from data_pipeline.tasks.common import FetchResult, RateLimiter, safe_call, throttle_sleep


def _parse_scale(scale_value: object) -> float | None:
    if scale_value is None or pd.isna(scale_value):
        return None
    if isinstance(scale_value, str):
        import re

        match = re.search(r"([\d.]+)", scale_value)
        if match:
            return float(match.group(1))
    if isinstance(scale_value, (int, float)):
        return float(scale_value)
    return None


def _apply_prefilters(
    rank_df: pd.DataFrame,
    ret_1y_min: float | None = None,
    ret_3y_min: float | None = None,
    ret_5y_min: float | None = None,
) -> pd.DataFrame:
    filtered = rank_df.copy()
    if ret_1y_min is not None and "近1年" in filtered.columns:
        col = pd.to_numeric(filtered["近1年"], errors="coerce")
        filtered = filtered[col >= ret_1y_min]
    if ret_3y_min is not None and "近3年" in filtered.columns:
        col = pd.to_numeric(filtered["近3年"], errors="coerce")
        filtered = filtered[col >= ret_3y_min]
    if ret_5y_min is not None and "近5年" in filtered.columns:
        col = pd.to_numeric(filtered["近5年"], errors="coerce")
        filtered = filtered[col >= ret_5y_min]
    return filtered


def _extract_fund_row(
    index: int,
    row: dict[str, Any],
    *,
    run_date: date,
    fund_type: str,
    min_scale: float,
    enrich_details: bool,
    request_interval: float,
    request_jitter: float,
    rate_limiter: RateLimiter | None,
) -> tuple[int, dict[str, Any] | None, list[dict[str, str]]]:
    code = str(row.get("基金代码", "")).zfill(6)
    name = row.get("基金简称")

    basic_df = None
    basic_err = None
    needs_basic = enrich_details or min_scale > 0
    if needs_basic:
        def _load_basic() -> pd.DataFrame:
            return ak.fund_individual_basic_info_xq(symbol=code)

        throttle_sleep(request_interval, request_jitter, rate_limiter=rate_limiter)
        basic_df, basic_err = safe_call(
            _load_basic,
            retries=2,
        )

    basic_map: dict[str, Any] = {}
    scale_raw = None
    if basic_df is not None and not basic_df.empty:
        basic_map = dict(zip(basic_df["item"], basic_df["value"], strict=False))
        scale_raw = basic_map.get("最新规模")

    scale = _parse_scale(scale_raw)
    if min_scale > 0 and (scale is None or scale < min_scale):
        return index, None, []

    manager = basic_map.get("基金经理")
    company = basic_map.get("基金公司")
    inception_date = basic_map.get("成立时间")

    mdd_1y = None
    mdd_3y = None
    sharpe_1y = None
    sharpe_3y = None
    if enrich_details:
        def _load_analysis() -> pd.DataFrame:
            return ak.fund_individual_analysis_xq(symbol=code)

        throttle_sleep(request_interval, request_jitter, rate_limiter=rate_limiter)
        analysis_df, _ = safe_call(
            _load_analysis,
            retries=1,
            delay=1.0,
        )
        if analysis_df is not None and not analysis_df.empty:
            a1 = analysis_df[analysis_df["周期"] == "近1年"]
            a3 = analysis_df[analysis_df["周期"] == "近3年"]
            if not a1.empty:
                mdd_1y = pd.to_numeric(a1.iloc[0].get("最大回撤"), errors="coerce")
                sharpe_1y = pd.to_numeric(a1.iloc[0].get("年化夏普比率"), errors="coerce")
            if not a3.empty:
                mdd_3y = pd.to_numeric(a3.iloc[0].get("最大回撤"), errors="coerce")
                sharpe_3y = pd.to_numeric(a3.iloc[0].get("年化夏普比率"), errors="coerce")

    rank_pct = None
    if enrich_details:
        def _load_rank_pct() -> pd.DataFrame:
            return ak.fund_open_fund_info_em(symbol=code, indicator="同类排名百分比")

        throttle_sleep(request_interval, request_jitter, rate_limiter=rate_limiter)
        rank_pct_df, _ = safe_call(
            _load_rank_pct,
            retries=1,
            delay=1.0,
        )
        if rank_pct_df is not None and not rank_pct_df.empty:
            latest = rank_pct_df.iloc[-1].to_dict()
            rank_pct = latest.get("同类型排名-每日近3月收益排名百分比")

    item = {
        "fund_code": code,
        "fund_name": name,
        "fund_type": fund_type,
        "run_date": str(run_date),
        "ret_1m": pd.to_numeric(row.get("近1月"), errors="coerce"),
        "ret_3m": pd.to_numeric(row.get("近3月"), errors="coerce"),
        "ret_6m": pd.to_numeric(row.get("近6月"), errors="coerce"),
        "ret_1y": pd.to_numeric(row.get("近1年"), errors="coerce"),
        "ret_3y": pd.to_numeric(row.get("近3年"), errors="coerce"),
        "ret_5y": pd.to_numeric(row.get("近5年"), errors="coerce"),
        "ret_ytd": pd.to_numeric(row.get("今年来"), errors="coerce"),
        "ret_since_inception": pd.to_numeric(row.get("成立来"), errors="coerce"),
        "fee": pd.to_numeric(row.get("手续费"), errors="coerce"),
        "nav": pd.to_numeric(row.get("单位净值"), errors="coerce"),
        "scale_billion": scale,
        "mdd_1y": mdd_1y,
        "mdd_3y": mdd_3y,
        "sharpe_1y": sharpe_1y,
        "sharpe_3y": sharpe_3y,
        "rank_pct": pd.to_numeric(rank_pct, errors="coerce"),
        "manager": manager,
        "company": company,
        "inception_date": inception_date,
        "source": "akshare",
        "fetch_status": "ok",
    }

    failures: list[dict[str, str]] = []
    if basic_err:
        failures.append(
            {
                "asset_type": "fund",
                "symbol": code,
                "run_date": str(run_date),
                "stage": "fund_basic_info",
                "error_message": basic_err,
                "error_type": classify_error_message(basic_err).value,
            }
        )
    return index, item, failures


def fetch_fund_metrics(
    run_date: date,
    fund_type: str = "全部",
    min_scale: float = 1.0,
    enrich_details: bool = False,
    ret_1y_min: float | None = None,
    ret_3y_min: float | None = None,
    ret_5y_min: float | None = None,
    limit: int | None = None,
    workers: int = 1,
    request_interval: float = 0.8,
    request_jitter: float = 0.3,
    rate_limiter: RateLimiter | None = None,
) -> FetchResult:
    def _load_rank() -> pd.DataFrame:
        return ak.fund_open_fund_rank_em(symbol=fund_type)

    rank_df, rank_err = safe_call(_load_rank)
    if rank_df is None or rank_df.empty:
        failure_frame = pd.DataFrame(
            [{
                "asset_type": "fund",
                "symbol": fund_type,
                "run_date": str(run_date),
                "stage": "fund_rank",
                "error_message": rank_err or "empty rank",
                "error_type": classify_error_message(rank_err or "empty rank").value,
            }]
        )
        return FetchResult(pd.DataFrame(), failure_frame)

    rank_df = _apply_prefilters(
        rank_df,
        ret_1y_min=ret_1y_min,
        ret_3y_min=ret_3y_min,
        ret_5y_min=ret_5y_min,
    )
    rank_df = rank_df.head(limit) if limit else rank_df
    rows: list[tuple[int, dict[str, Any]]] = []
    failures: list[dict[str, str]] = []
    input_rows = rank_df.to_dict(orient="records")
    worker_count = max(1, workers)

    def _run_one(idx: int, row_data: dict[str, Any]) -> tuple[int, dict[str, Any] | None, list[dict[str, str]]]:
        return _extract_fund_row(
            idx,
            row_data,
            run_date=run_date,
            fund_type=fund_type,
            min_scale=min_scale,
            enrich_details=enrich_details,
            request_interval=request_interval,
            request_jitter=request_jitter,
            rate_limiter=rate_limiter,
        )

    if worker_count == 1:
        for idx, row_data in enumerate(input_rows):
            idx_out, item, item_failures = _run_one(idx, row_data)
            if item is not None:
                rows.append((idx_out, item))
            failures.extend(item_failures)
    else:
        with ThreadPoolExecutor(max_workers=worker_count) as executor:
            futures = {executor.submit(_run_one, idx, row_data): idx for idx, row_data in enumerate(input_rows)}
            for future in as_completed(futures):
                idx_out = futures[future]
                try:
                    _, item, item_failures = future.result()
                    if item is not None:
                        rows.append((idx_out, item))
                    failures.extend(item_failures)
                except Exception as exc:  # noqa: BLE001
                    symbol = str(input_rows[idx_out].get("基金代码", "")).zfill(6)
                    failures.append(
                        {
                            "asset_type": "fund",
                            "symbol": symbol,
                            "run_date": str(run_date),
                            "stage": "fund_worker",
                            "error_message": str(exc),
                            "error_type": classify_error_message(str(exc)).value,
                        }
                    )

    ordered_rows = [item for _, item in sorted(rows, key=lambda x: x[0])]
    return FetchResult(pd.DataFrame(ordered_rows), pd.DataFrame(failures))
