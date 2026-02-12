"""Tests for stock task operations."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from data_pipeline.tasks.stock_tasks import fetch_stock_quotes


def test_fetch_stock_quotes_success(mock_ak_stock_spot, mock_throttle_sleep, run_date) -> None:
    """Test successful stock quote fetch."""
    mock_ak_stock_spot.return_value = pd.DataFrame(
        [
            {
                "代码": "000001",
                "名称": "平安银行",
                "最新价": 10.2,
                "涨跌幅": 1.2,
                "成交量": 1000,
            },
            {"代码": "000002", "名称": "万科A", "最新价": 8.5, "涨跌幅": -0.8, "成交量": 2000},
        ]
    )
    result = fetch_stock_quotes(run_date=run_date, limit=1)
    assert len(result.frame) == 1
    assert result.failures.empty
    assert result.frame.iloc[0]["symbol"] == "000001"
    assert result.frame.iloc[0]["fetch_status"] == "ok"


def test_fetch_stock_quotes_returns_failure_when_spot_empty(
    mock_ak_stock_spot, mock_throttle_sleep, run_date
) -> None:
    """Test that empty spot response generates a failure."""
    mock_ak_stock_spot.return_value = pd.DataFrame()
    result = fetch_stock_quotes(run_date=run_date)
    assert result.frame.empty
    assert len(result.failures) == 1
    assert result.failures.iloc[0]["stage"] == "stock_spot"
