"""Tests for data quality checks."""

from __future__ import annotations

import pytest

from data_pipeline.quality import QualityStatus
from data_pipeline.quality.check_data_health import QualityThresholds, check_data_health


def test_quality_ok(quality_ok_fund_df, quality_ok_stock_df) -> None:
    """Test that healthy data returns OK status."""
    report = check_data_health(quality_ok_fund_df, quality_ok_stock_df, 0, 0, QualityThresholds())
    assert report["status"] == QualityStatus.OK


def test_quality_failed_when_no_data(empty_fund_df, empty_stock_df) -> None:
    """Test that missing data returns FAILED status."""
    report = check_data_health(empty_fund_df, empty_stock_df, 5, 3, QualityThresholds())
    assert report["status"] == QualityStatus.FAILED


def test_quality_degraded_with_anomalies() -> None:
    """Test that anomalous data returns DEGRADED status."""
    import pandas as pd

    fund_df = pd.DataFrame(
        {
            "ret_1y": [10.1, 500.0],  # 500% is anomalous
            "ret_3y": [23.3, 18.1],
            "scale_billion": [12.0, 8.5],
        }
    )
    stock_df = pd.DataFrame(
        {
            "close_price": [10.5, 22.2],
            "pct_change": [1.1, -0.5],
            "volume": [100000, 230000],
        }
    )
    thresholds = QualityThresholds(anomaly_warn=0.01, anomaly_fail=0.50)
    report = check_data_health(fund_df, stock_df, 0, 0, thresholds)
    assert report["status"] in (QualityStatus.DEGRADED, QualityStatus.FAILED)
