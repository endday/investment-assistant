"""Tests for retry flow operations."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from data_pipeline.config import PipelineConfig
from data_pipeline.flows.retry_flow import run_retry_failures
from data_pipeline.storage.warehouse import Warehouse
from data_pipeline.tasks.common import FetchResult


@pytest.fixture
def retry_setup(tmp_dir, run_date) -> dict:
    """Create a test setup for retry flow tests."""
    base_dir = tmp_dir / "data"
    config = PipelineConfig(run_date=run_date, base_dir=base_dir)
    warehouse = Warehouse(config.warehouse_path)
    warehouse.init_tables()
    return {
        "config": config,
        "warehouse": warehouse,
    }


def test_retry_summary_when_no_pending_failures(retry_setup) -> None:
    """Test that retry summary is empty when there are no pending failures."""
    result = run_retry_failures(retry_setup["config"], max_items=100)
    assert result["retry_hit_count"] == 0
    assert result["recovered_count"] == 0
    assert result["remaining_unresolved_count"] == 0
    assert result["stage_breakdown"] == {}
    assert result["unresolved_total"] == 0


def test_retry_summary_with_stage_breakdown(retry_setup) -> None:
    """Test that retry summary correctly tracks stage breakdown."""
    warehouse = retry_setup["warehouse"]
    config = retry_setup["config"]

    warehouse.append_failures(
        pd.DataFrame(
            [
                {
                    "asset_type": "stock",
                    "symbol": "A_SHARE",
                    "run_date": "2026-02-11",
                    "stage": "stock_spot",
                    "error_message": "network timeout",
                },
                {
                    "asset_type": "fund",
                    "symbol": "全部",
                    "run_date": "2026-02-11",
                    "stage": "fund_rank",
                    "error_message": "empty rank",
                },
            ]
        )
    )

    stock_frame = pd.DataFrame(
        [
            {
                "symbol": "000001",
                "stock_name": "平安银行",
                "run_date": "2026-02-11",
                "close_price": 10.5,
                "pct_change": 1.2,
                "volume": 1000.0,
                "source": "akshare",
                "fetch_status": "ok",
            }
        ]
    )

    with patch("data_pipeline.flows.retry_flow.fetch_fund_metrics") as mock_fund_fetch:
        with patch("data_pipeline.flows.retry_flow.fetch_stock_quotes") as mock_stock_fetch:
            mock_stock_fetch.return_value = FetchResult(stock_frame, pd.DataFrame())
            mock_fund_fetch.return_value = FetchResult(pd.DataFrame(), pd.DataFrame())

            result = run_retry_failures(config, max_items=100)

    assert result["retry_hit_count"] == 2
    assert result["recovered_count"] == 1
    assert result["remaining_unresolved_count"] == 1
    assert result["resolved"] == 1
    assert result["retried_failed"] == 1
    assert result["unresolved_total"] == 1

    stage_breakdown = result["stage_breakdown"]
    assert stage_breakdown["stock_spot"]["retry_hit_count"] == 1
    assert stage_breakdown["stock_spot"]["recovered_count"] == 1
    assert stage_breakdown["stock_spot"]["remaining_unresolved_count"] == 0
    assert stage_breakdown["fund_rank"]["retry_hit_count"] == 1
    assert stage_breakdown["fund_rank"]["recovered_count"] == 0
    assert stage_breakdown["fund_rank"]["remaining_unresolved_count"] == 1
