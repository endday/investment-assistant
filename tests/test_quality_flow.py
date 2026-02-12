"""Tests for quality_flow.py - run_quality_gate function."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from data_pipeline.config import PipelineConfig
from data_pipeline.quality import QualityStatus
from data_pipeline.quality.check_data_health import QualityThresholds


@pytest.fixture
def mock_config(tmp_dir: Path, run_date: date) -> PipelineConfig:
    """Create a PipelineConfig with temporary base directory."""
    return PipelineConfig(
        run_date=run_date,
        base_dir=tmp_dir,
        fund_type="混合型",
        min_scale=2.0,
        enrich_details=True,
        ret_1y_min=5.0,
        ret_3y_min=10.0,
        ret_5y_min=20.0,
        limit=100,
        workers=2,
        request_interval=0.5,
        request_jitter=0.2,
    )


@pytest.fixture
def ok_fund_df() -> pd.DataFrame:
    """Return a fund DataFrame that passes quality checks."""
    return pd.DataFrame(
        {
            "ret_1y": [10.1, 5.2, 8.3],
            "ret_3y": [23.3, 18.1, 15.5],
            "scale_billion": [12.0, 8.5, 5.2],
        }
    )


@pytest.fixture
def ok_stock_df() -> pd.DataFrame:
    """Return a stock DataFrame that passes quality checks."""
    return pd.DataFrame(
        {
            "close_price": [10.5, 22.2, 15.0],
            "pct_change": [1.1, -0.5, 2.3],
            "volume": [100000, 230000, 150000],
        }
    )


@pytest.fixture
def empty_fund_df() -> pd.DataFrame:
    """Return an empty fund DataFrame."""
    return pd.DataFrame()


@pytest.fixture
def empty_stock_df() -> pd.DataFrame:
    """Return an empty stock DataFrame."""
    return pd.DataFrame()


class TestRunQualityGate:
    """Tests for run_quality_gate function."""

    def test_normal_quality_check_passes(
        self,
        mock_config: PipelineConfig,
        ok_fund_df: pd.DataFrame,
        ok_stock_df: pd.DataFrame,
    ) -> None:
        """Test that normal data passes quality check."""
        with patch(
            "data_pipeline.flows.quality_flow.Warehouse"
        ) as mock_warehouse_class:
            mock_warehouse = MagicMock()
            mock_warehouse_class.return_value = mock_warehouse
            mock_warehouse.load_table_for_date.side_effect = [
                ok_fund_df,
                ok_stock_df,
            ]
            mock_warehouse.unresolved_failure_counts.return_value = {
                "fund": 0,
                "stock": 0,
            }

            from data_pipeline.flows.quality_flow import run_quality_gate

            result = run_quality_gate(mock_config)

            assert result["status"] == QualityStatus.OK
            assert result["fund"]["status"] == QualityStatus.OK
            assert result["stock"]["status"] == QualityStatus.OK
            mock_warehouse.init_tables.assert_called_once()

    def test_quality_check_fails_with_low_coverage(
        self,
        mock_config: PipelineConfig,
        empty_fund_df: pd.DataFrame,
        empty_stock_df: pd.DataFrame,
    ) -> None:
        """Test that quality check fails when coverage is low."""
        with patch(
            "data_pipeline.flows.quality_flow.Warehouse"
        ) as mock_warehouse_class:
            mock_warehouse = MagicMock()
            mock_warehouse_class.return_value = mock_warehouse
            mock_warehouse.load_table_for_date.side_effect = [
                empty_fund_df,
                empty_stock_df,
            ]
            mock_warehouse.unresolved_failure_counts.return_value = {
                "fund": 0,
                "stock": 0,
            }

            from data_pipeline.flows.quality_flow import run_quality_gate

            result = run_quality_gate(mock_config, write_report=False)

            assert result["status"] == QualityStatus.FAILED

    def test_custom_thresholds_configuration(
        self,
        mock_config: PipelineConfig,
        ok_fund_df: pd.DataFrame,
        ok_stock_df: pd.DataFrame,
    ) -> None:
        """Test that custom thresholds are properly applied."""
        with patch(
            "data_pipeline.flows.quality_flow.Warehouse"
        ) as mock_warehouse_class:
            mock_warehouse = MagicMock()
            mock_warehouse_class.return_value = mock_warehouse
            mock_warehouse.load_table_for_date.side_effect = [
                ok_fund_df,
                ok_stock_df,
            ]
            mock_warehouse.unresolved_failure_counts.return_value = {
                "fund": 0,
                "stock": 0,
            }

            from data_pipeline.flows.quality_flow import run_quality_gate

            custom_thresholds = QualityThresholds(
                coverage_warn=0.99,
                coverage_fail=0.95,
                missing_warn=0.05,
                missing_fail=0.10,
                anomaly_warn=0.01,
                anomaly_fail=0.05,
            )

            result = run_quality_gate(
                mock_config, thresholds=custom_thresholds, write_report=False
            )

            # Verify custom thresholds are used
            assert result["thresholds"]["coverage_warn"] == 0.99
            assert result["thresholds"]["coverage_fail"] == 0.95
            assert result["thresholds"]["missing_warn"] == 0.05
            assert result["thresholds"]["missing_fail"] == 0.10
            assert result["thresholds"]["anomaly_warn"] == 0.01
            assert result["thresholds"]["anomaly_fail"] == 0.05

    def test_write_report_false_does_not_create_file(
        self,
        mock_config: PipelineConfig,
        ok_fund_df: pd.DataFrame,
        ok_stock_df: pd.DataFrame,
        tmp_dir: Path,
    ) -> None:
        """Test that write_report=False does not create report file."""
        with patch(
            "data_pipeline.flows.quality_flow.Warehouse"
        ) as mock_warehouse_class:
            mock_warehouse = MagicMock()
            mock_warehouse_class.return_value = mock_warehouse
            mock_warehouse.load_table_for_date.side_effect = [
                ok_fund_df,
                ok_stock_df,
            ]
            mock_warehouse.unresolved_failure_counts.return_value = {
                "fund": 0,
                "stock": 0,
            }

            import os

            original_cwd = os.getcwd()
            os.chdir(tmp_dir)

            try:
                from data_pipeline.flows.quality_flow import run_quality_gate

                result = run_quality_gate(mock_config, write_report=False)

                # Check no report file is created in temp directory
                report_path = (
                    tmp_dir
                    / "reports"
                    / "daily"
                    / mock_config.run_date.isoformat()
                    / "quality_report.json"
                )
                assert not report_path.exists()
                assert result["status"] == QualityStatus.OK
            finally:
                os.chdir(original_cwd)

    def test_write_report_true_creates_valid_json(
        self,
        mock_config: PipelineConfig,
        ok_fund_df: pd.DataFrame,
        ok_stock_df: pd.DataFrame,
        tmp_dir: Path,
    ) -> None:
        """Test that write_report=True creates a valid JSON report file."""
        with patch(
            "data_pipeline.flows.quality_flow.Warehouse"
        ) as mock_warehouse_class:
            mock_warehouse = MagicMock()
            mock_warehouse_class.return_value = mock_warehouse
            mock_warehouse.load_table_for_date.side_effect = [
                ok_fund_df,
                ok_stock_df,
            ]
            mock_warehouse.unresolved_failure_counts.return_value = {
                "fund": 0,
                "stock": 0,
            }

            # Change to temp directory to avoid polluting project
            import os

            original_cwd = os.getcwd()
            os.chdir(tmp_dir)

            try:
                from data_pipeline.flows.quality_flow import run_quality_gate

                result = run_quality_gate(mock_config, write_report=True)

                # Check report file exists
                report_path = (
                    tmp_dir
                    / "reports"
                    / "daily"
                    / mock_config.run_date.isoformat()
                    / "quality_report.json"
                )
                assert report_path.exists()

                # Verify JSON content
                with open(report_path, encoding="utf-8") as f:
                    report_data = json.load(f)

                assert "config" in report_data
                assert "report" in report_data
                assert report_data["config"]["run_date"] == mock_config.run_date.isoformat()
                assert report_data["config"]["fund_type"] == mock_config.fund_type
                assert report_data["config"]["min_scale"] == mock_config.min_scale
                assert report_data["config"]["enrich_details"] == mock_config.enrich_details
                assert report_data["report"]["status"] == QualityStatus.OK

            finally:
                os.chdir(original_cwd)

    def test_empty_data_returns_failed_status(
        self,
        mock_config: PipelineConfig,
        empty_fund_df: pd.DataFrame,
        empty_stock_df: pd.DataFrame,
    ) -> None:
        """Test that empty data results in FAILED status."""
        with patch(
            "data_pipeline.flows.quality_flow.Warehouse"
        ) as mock_warehouse_class:
            mock_warehouse = MagicMock()
            mock_warehouse_class.return_value = mock_warehouse
            mock_warehouse.load_table_for_date.side_effect = [
                empty_fund_df,
                empty_stock_df,
            ]
            mock_warehouse.unresolved_failure_counts.return_value = {
                "fund": 0,
                "stock": 0,
            }

            from data_pipeline.flows.quality_flow import run_quality_gate

            result = run_quality_gate(mock_config, write_report=False)

            assert result["status"] == QualityStatus.FAILED
            assert result["fund"]["status"] == QualityStatus.FAILED
            assert result["stock"]["status"] == QualityStatus.FAILED
            assert result["fund"]["coverage"] == 0.0
            assert result["stock"]["coverage"] == 0.0

    def test_unresolved_failures_affect_coverage(
        self,
        mock_config: PipelineConfig,
        ok_fund_df: pd.DataFrame,
        ok_stock_df: pd.DataFrame,
    ) -> None:
        """Test that unresolved failures affect coverage calculation."""
        with patch(
            "data_pipeline.flows.quality_flow.Warehouse"
        ) as mock_warehouse_class:
            mock_warehouse = MagicMock()
            mock_warehouse_class.return_value = mock_warehouse
            mock_warehouse.load_table_for_date.side_effect = [
                ok_fund_df,
                ok_stock_df,
            ]
            # Simulate unresolved failures
            mock_warehouse.unresolved_failure_counts.return_value = {
                "fund": 10,
                "stock": 5,
            }

            from data_pipeline.flows.quality_flow import run_quality_gate

            result = run_quality_gate(mock_config, write_report=False)

            # Coverage should be affected by unresolved failures
            # fund_df has 3 rows + 10 failures = 13 total, coverage = 3/13
            assert result["fund"]["unresolved_failures"] == 10
            assert result["stock"]["unresolved_failures"] == 5
            assert result["fund"]["total"] == 13
            assert result["stock"]["total"] == 8

    def test_unresolved_failures_cause_degraded_status(
        self,
        mock_config: PipelineConfig,
        ok_fund_df: pd.DataFrame,
        ok_stock_df: pd.DataFrame,
    ) -> None:
        """Test that high unresolved failures can cause DEGRADED or FAILED status."""
        with patch(
            "data_pipeline.flows.quality_flow.Warehouse"
        ) as mock_warehouse_class:
            mock_warehouse = MagicMock()
            mock_warehouse_class.return_value = mock_warehouse
            mock_warehouse.load_table_for_date.side_effect = [
                ok_fund_df,
                ok_stock_df,
            ]
            # High unresolved failures to push coverage below warning threshold
            mock_warehouse.unresolved_failure_counts.return_value = {
                "fund": 100,
                "stock": 50,
            }

            from data_pipeline.flows.quality_flow import run_quality_gate

            result = run_quality_gate(mock_config, write_report=False)

            # With 3 rows and 100 failures, coverage = 3/103 ~ 0.029
            # This is below coverage_fail (0.80), so status should be FAILED
            assert result["fund"]["coverage"] < 0.80
            assert result["status"] in (QualityStatus.DEGRADED, QualityStatus.FAILED)

    def test_logging_called_correctly(
        self,
        mock_config: PipelineConfig,
        ok_fund_df: pd.DataFrame,
        ok_stock_df: pd.DataFrame,
    ) -> None:
        """Test that logging is called with correct information."""
        with patch(
            "data_pipeline.flows.quality_flow.Warehouse"
        ) as mock_warehouse_class:
            with patch("data_pipeline.flows.quality_flow.log") as mock_logger:
                mock_warehouse = MagicMock()
                mock_warehouse_class.return_value = mock_warehouse
                mock_warehouse.load_table_for_date.side_effect = [
                    ok_fund_df,
                    ok_stock_df,
                ]
                mock_warehouse.unresolved_failure_counts.return_value = {
                    "fund": 0,
                    "stock": 0,
                }

                from data_pipeline.flows.quality_flow import run_quality_gate

                run_quality_gate(mock_config, write_report=False)

                # Verify logging calls
                assert mock_logger.info.call_count >= 2
                # Check first log call (quality_gate_start)
                first_call_args = mock_logger.info.call_args_list[0]
                assert first_call_args[0][0] == "quality_gate_start"

    def test_report_contains_config_snapshot(
        self,
        mock_config: PipelineConfig,
        ok_fund_df: pd.DataFrame,
        ok_stock_df: pd.DataFrame,
        tmp_dir: Path,
    ) -> None:
        """Test that report file contains full config snapshot."""
        with patch(
            "data_pipeline.flows.quality_flow.Warehouse"
        ) as mock_warehouse_class:
            mock_warehouse = MagicMock()
            mock_warehouse_class.return_value = mock_warehouse
            mock_warehouse.load_table_for_date.side_effect = [
                ok_fund_df,
                ok_stock_df,
            ]
            mock_warehouse.unresolved_failure_counts.return_value = {
                "fund": 0,
                "stock": 0,
            }

            import os

            original_cwd = os.getcwd()
            os.chdir(tmp_dir)

            try:
                from data_pipeline.flows.quality_flow import run_quality_gate

                run_quality_gate(mock_config, write_report=True)

                report_path = (
                    tmp_dir
                    / "reports"
                    / "daily"
                    / mock_config.run_date.isoformat()
                    / "quality_report.json"
                )
                with open(report_path, encoding="utf-8") as f:
                    report_data = json.load(f)

                config = report_data["config"]
                assert config["ret_1y_min"] == mock_config.ret_1y_min
                assert config["ret_3y_min"] == mock_config.ret_3y_min
                assert config["ret_5y_min"] == mock_config.ret_5y_min
                assert config["limit"] == mock_config.limit
                assert config["workers"] == mock_config.workers
                assert config["request_interval"] == mock_config.request_interval
                assert config["request_jitter"] == mock_config.request_jitter

            finally:
                os.chdir(original_cwd)

    def test_degraded_status_with_anomalies(
        self,
        mock_config: PipelineConfig,
    ) -> None:
        """Test that anomalous data results in DEGRADED status."""
        # Create fund data with anomalies
        fund_df_with_anomaly = pd.DataFrame(
            {
                "ret_1y": [10.1, 500.0],  # 500% is anomalous
                "ret_3y": [23.3, 18.1],
                "scale_billion": [12.0, 8.5],
            }
        )
        stock_df_ok = pd.DataFrame(
            {
                "close_price": [10.5, 22.2],
                "pct_change": [1.1, -0.5],
                "volume": [100000, 230000],
            }
        )

        with patch(
            "data_pipeline.flows.quality_flow.Warehouse"
        ) as mock_warehouse_class:
            mock_warehouse = MagicMock()
            mock_warehouse_class.return_value = mock_warehouse
            mock_warehouse.load_table_for_date.side_effect = [
                fund_df_with_anomaly,
                stock_df_ok,
            ]
            mock_warehouse.unresolved_failure_counts.return_value = {
                "fund": 0,
                "stock": 0,
            }

            from data_pipeline.flows.quality_flow import run_quality_gate

            # Use thresholds that will catch the anomaly
            thresholds = QualityThresholds(anomaly_warn=0.01, anomaly_fail=0.50)
            result = run_quality_gate(
                mock_config, thresholds=thresholds, write_report=False
            )

            # Should be DEGRADED due to 50% anomaly rate (1 out of 2 rows)
            assert result["status"] in (QualityStatus.DEGRADED, QualityStatus.FAILED)
            assert result["fund"]["anomaly_rate"] == 0.5
