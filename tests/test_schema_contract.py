"""Schema contract validation tests.

These tests verify that database tables and report files conform to expected schemas.
Run with: python -m pytest tests/test_schema_contract.py -v
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from data_pipeline.quality import QualityStatus
from data_pipeline.storage.warehouse import Warehouse


# Expected column sets for each table
FUND_METRICS_COLUMNS = {
    "fund_code",
    "fund_name",
    "fund_type",
    "run_date",
    "ret_1m",
    "ret_3m",
    "ret_6m",
    "ret_1y",
    "ret_3y",
    "ret_5y",
    "ret_ytd",
    "ret_since_inception",
    "fee",
    "nav",
    "scale_billion",
    "mdd_1y",
    "mdd_3y",
    "sharpe_1y",
    "sharpe_3y",
    "rank_pct",
    "manager",
    "company",
    "inception_date",
    "source",
    "fetch_status",
}

STOCK_QUOTES_COLUMNS = {
    "symbol",
    "stock_name",
    "run_date",
    "close_price",
    "pct_change",
    "volume",
    "source",
    "fetch_status",
}

FETCH_FAILURES_COLUMNS = {
    "failure_id",
    "asset_type",
    "symbol",
    "run_date",
    "stage",
    "error_message",
    "resolved",
    "retry_count",
    "last_retry_at",
    "created_at",
}

QUALITY_REPORT_REQUIRED_KEYS = {
    "config",
    "report",
}

QUALITY_THRESHOLD_KEYS = {
    "coverage_warn",
    "coverage_fail",
    "missing_warn",
    "missing_fail",
    "anomaly_warn",
    "anomaly_fail",
}

ASSET_REPORT_KEYS = {
    "status",
    "success",
    "total",
    "coverage",
    "missing_rate",
    "anomaly_rate",
    "unresolved_failures",
}


@pytest.fixture
def warehouse(tmp_dir) -> Warehouse:
    """Create a warehouse with initialized tables."""
    db_path = tmp_dir / "warehouse" / "fund_picker.duckdb"
    wh = Warehouse(db_path)
    wh.init_tables()
    return wh


class TestFundMetricsSchema:
    """Tests for fund_metrics_daily table schema."""

    def test_fund_metrics_table_exists(self, warehouse) -> None:
        """Test that fund_metrics_daily table exists."""
        with warehouse._connect() as con:  # noqa: SLF001
            result = con.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_name = 'fund_metrics_daily'"
            ).fetchone()
        assert result is not None

    def test_fund_metrics_has_required_columns(self, warehouse) -> None:
        """Test that fund_metrics_daily has all required columns."""
        with warehouse._connect() as con:  # noqa: SLF001
            columns = con.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'fund_metrics_daily'"
            ).fetchall()
        actual_columns = {row[0] for row in columns}
        missing = FUND_METRICS_COLUMNS - actual_columns
        assert not missing, f"Missing columns in fund_metrics_daily: {missing}"


class TestStockQuotesSchema:
    """Tests for stock_quotes_daily table schema."""

    def test_stock_quotes_table_exists(self, warehouse) -> None:
        """Test that stock_quotes_daily table exists."""
        with warehouse._connect() as con:  # noqa: SLF001
            result = con.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_name = 'stock_quotes_daily'"
            ).fetchone()
        assert result is not None

    def test_stock_quotes_has_required_columns(self, warehouse) -> None:
        """Test that stock_quotes_daily has all required columns."""
        with warehouse._connect() as con:  # noqa: SLF001
            columns = con.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'stock_quotes_daily'"
            ).fetchall()
        actual_columns = {row[0] for row in columns}
        missing = STOCK_QUOTES_COLUMNS - actual_columns
        assert not missing, f"Missing columns in stock_quotes_daily: {missing}"


class TestFetchFailuresSchema:
    """Tests for fetch_failures table schema."""

    def test_fetch_failures_table_exists(self, warehouse) -> None:
        """Test that fetch_failures table exists."""
        with warehouse._connect() as con:  # noqa: SLF001
            result = con.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_name = 'fetch_failures'"
            ).fetchone()
        assert result is not None

    def test_fetch_failures_has_required_columns(self, warehouse) -> None:
        """Test that fetch_failures has all required columns."""
        with warehouse._connect() as con:  # noqa: SLF001
            columns = con.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'fetch_failures'"
            ).fetchall()
        actual_columns = {row[0] for row in columns}
        missing = FETCH_FAILURES_COLUMNS - actual_columns
        assert not missing, f"Missing columns in fetch_failures: {missing}"


class TestQualityReportContract:
    """Tests for quality_report.json contract."""

    @pytest.fixture
    def sample_quality_report(self, tmp_dir, quality_ok_fund_df, quality_ok_stock_df) -> Path:
        """Generate a sample quality report for testing."""
        from data_pipeline.quality.check_data_health import QualityThresholds, check_data_health

        report = check_data_health(quality_ok_fund_df, quality_ok_stock_df, 0, 0, QualityThresholds())
        output = {
            "config": {
                "run_date": "2026-02-11",
                "fund_type": "全部",
                "min_scale": 0.0,
                "limit": None,
            },
            "report": report,
        }
        report_path = tmp_dir / "quality_report.json"
        report_path.write_text(json.dumps(output, default=str, ensure_ascii=False, indent=2), encoding="utf-8")
        return report_path

    def test_quality_report_has_required_top_level_keys(self, sample_quality_report) -> None:
        """Test that quality report has all required top-level keys."""
        content = json.loads(sample_quality_report.read_text(encoding="utf-8"))
        missing = QUALITY_REPORT_REQUIRED_KEYS - set(content.keys())
        assert not missing, f"Missing top-level keys: {missing}"

    def test_quality_report_status_is_valid(self, sample_quality_report) -> None:
        """Test that status is a valid QualityStatus value."""
        content = json.loads(sample_quality_report.read_text(encoding="utf-8"))
        valid_statuses = {s.value for s in QualityStatus}
        report = content.get("report", {})
        assert report["status"] in valid_statuses, f"Invalid status: {report['status']}"

    def test_quality_report_thresholds_has_required_keys(self, sample_quality_report) -> None:
        """Test that thresholds section has all required keys."""
        content = json.loads(sample_quality_report.read_text(encoding="utf-8"))
        report = content.get("report", {})
        thresholds = report.get("thresholds", {})
        missing = QUALITY_THRESHOLD_KEYS - set(thresholds.keys())
        assert not missing, f"Missing threshold keys: {missing}"

    def test_quality_report_fund_section_has_required_keys(self, sample_quality_report) -> None:
        """Test that fund section has all required keys."""
        content = json.loads(sample_quality_report.read_text(encoding="utf-8"))
        report = content.get("report", {})
        fund = report.get("fund", {})
        missing = ASSET_REPORT_KEYS - set(fund.keys())
        assert not missing, f"Missing fund report keys: {missing}"

    def test_quality_report_stock_section_has_required_keys(self, sample_quality_report) -> None:
        """Test that stock section has all required keys."""
        content = json.loads(sample_quality_report.read_text(encoding="utf-8"))
        report = content.get("report", {})
        stock = report.get("stock", {})
        missing = ASSET_REPORT_KEYS - set(stock.keys())
        assert not missing, f"Missing stock report keys: {missing}"

    def test_quality_report_thresholds_are_valid_ranges(self, sample_quality_report) -> None:
        """Test that threshold values are in valid ranges."""
        content = json.loads(sample_quality_report.read_text(encoding="utf-8"))
        report = content.get("report", {})
        thresholds = report["thresholds"]

        # Coverage thresholds should be between 0 and 1
        assert 0 <= thresholds["coverage_warn"] <= 1
        assert 0 <= thresholds["coverage_fail"] <= 1
        assert thresholds["coverage_warn"] >= thresholds["coverage_fail"]

        # Missing thresholds should be between 0 and 1
        assert 0 <= thresholds["missing_warn"] <= 1
        assert 0 <= thresholds["missing_fail"] <= 1
        assert thresholds["missing_warn"] <= thresholds["missing_fail"]

        # Anomaly thresholds should be between 0 and 1
        assert 0 <= thresholds["anomaly_warn"] <= 1
        assert 0 <= thresholds["anomaly_fail"] <= 1
        assert thresholds["anomaly_warn"] <= thresholds["anomaly_fail"]
