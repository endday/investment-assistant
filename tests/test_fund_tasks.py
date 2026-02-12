"""Tests for fund task operations."""

from __future__ import annotations

from datetime import date
from unittest.mock import patch

import pandas as pd
import pytest

from data_pipeline.tasks.fund_tasks import fetch_fund_metrics


def test_fetch_fund_metrics_returns_failure_when_rank_empty(mock_ak_fund_rank, mock_throttle_sleep, run_date) -> None:
    """Test that empty rank response generates a failure."""
    mock_ak_fund_rank.return_value = pd.DataFrame()
    result = fetch_fund_metrics(run_date=run_date, fund_type="全部", min_scale=0.0)
    assert result.frame.empty
    assert len(result.failures) == 1
    assert result.failures.iloc[0]["stage"] == "fund_rank"


def test_fetch_fund_metrics_applies_min_scale_filter(
    mock_ak_fund_rank, mock_ak_fund_basic, mock_throttle_sleep, run_date
) -> None:
    """Test that min_scale filter is applied correctly."""
    mock_ak_fund_rank.return_value = pd.DataFrame(
        [
            {"基金代码": "1", "基金简称": "A基金", "近1月": "1.0", "近3月": "2.0"},
            {"基金代码": "2", "基金简称": "B基金", "近1月": "3.0", "近3月": "4.0"},
        ]
    )

    def _basic_side_effect(symbol: str) -> pd.DataFrame:
        scale = "0.6亿元" if symbol == "000001" else "2.3亿元"
        return pd.DataFrame(
            {
                "item": ["最新规模", "基金经理", "基金公司", "成立时间"],
                "value": [scale, "经理", "公司", "2020-01-01"],
            }
        )

    mock_ak_fund_basic.side_effect = _basic_side_effect
    result = fetch_fund_metrics(run_date=run_date, fund_type="全部", min_scale=1.0)
    assert len(result.frame) == 1
    assert result.frame.iloc[0]["fund_code"] == "000002"


def test_fetch_fund_metrics_skips_detail_calls_when_not_enriched(
    mock_ak_fund_rank, mock_ak_fund_basic, mock_throttle_sleep, run_date
) -> None:
    """Test that detail enrichment is skipped when not requested."""
    mock_ak_fund_rank.return_value = pd.DataFrame([{"基金代码": "1", "基金简称": "A基金"}])
    mock_ak_fund_basic.return_value = pd.DataFrame({"item": ["最新规模"], "value": ["3.2亿元"]})

    with patch("data_pipeline.tasks.fund_tasks.ak.fund_individual_analysis_xq") as mock_analysis:
        with patch("data_pipeline.tasks.fund_tasks.ak.fund_open_fund_info_em") as mock_rank_pct:
            result = fetch_fund_metrics(
                run_date=run_date,
                fund_type="全部",
                min_scale=0.0,
                enrich_details=False,
            )
            assert len(result.frame) == 1
            mock_analysis.assert_not_called()
            mock_rank_pct.assert_not_called()


def test_fetch_fund_metrics_supports_concurrent_workers(
    mock_ak_fund_rank, mock_ak_fund_basic, mock_throttle_sleep, run_date
) -> None:
    """Test that workers parameter supports concurrent per-fund processing."""
    mock_ak_fund_rank.return_value = pd.DataFrame(
        [
            {"基金代码": "1", "基金简称": "A基金", "近1月": "1.0"},
            {"基金代码": "2", "基金简称": "B基金", "近1月": "2.0"},
        ]
    )
    mock_ak_fund_basic.return_value = pd.DataFrame({"item": ["最新规模"], "value": ["3.2亿元"]})

    result = fetch_fund_metrics(
        run_date=run_date,
        fund_type="全部",
        min_scale=1.0,
        workers=2,
    )

    assert len(result.frame) == 2
    assert result.failures.empty
