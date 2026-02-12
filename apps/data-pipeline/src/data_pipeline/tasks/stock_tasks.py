from __future__ import annotations

from datetime import date

import akshare as ak
import pandas as pd

from data_pipeline.storage.warehouse import classify_error_message
from data_pipeline.tasks.common import FetchResult, RateLimiter, safe_call, throttle_sleep


def fetch_stock_quotes(
    run_date: date,
    limit: int | None = None,
    request_interval: float = 0.8,
    request_jitter: float = 0.3,
    rate_limiter: RateLimiter | None = None,
) -> FetchResult:
    throttle_sleep(request_interval, request_jitter, rate_limiter=rate_limiter)
    spot_df, spot_err = safe_call(ak.stock_zh_a_spot_em)
    if spot_df is None or spot_df.empty:
        failures = pd.DataFrame(
            [{
                "asset_type": "stock",
                "symbol": "A_SHARE",
                "run_date": str(run_date),
                "stage": "stock_spot",
                "error_message": spot_err or "empty spot",
                "error_type": classify_error_message(spot_err or "empty spot").value,
            }]
        )
        return FetchResult(pd.DataFrame(), failures)

    frame = spot_df.head(limit) if limit else spot_df
    frame = frame.rename(
        columns={
            "代码": "symbol",
            "名称": "stock_name",
            "最新价": "close_price",
            "涨跌幅": "pct_change",
            "成交量": "volume",
        }
    )

    selected = frame[["symbol", "stock_name", "close_price", "pct_change", "volume"]].copy()
    selected["run_date"] = str(run_date)
    selected["source"] = "akshare"
    selected["fetch_status"] = "ok"

    return FetchResult(selected, pd.DataFrame())
