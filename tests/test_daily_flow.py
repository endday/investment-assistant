"""Tests for daily flow operations."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from data_pipeline.config import PipelineConfig
from data_pipeline.flows.daily_flow import (
    _export_fund_compare_sheet,
    _serialize_config,
    default_config_for_today,
    run_daily_pipeline,
)
from data_pipeline.tasks.common import FetchResult


@pytest.fixture
def daily_flow_setup(tmp_dir, run_date) -> dict:
    """Create a test setup for daily flow tests."""
    base_dir = tmp_dir / "data"
    config = PipelineConfig(run_date=run_date, base_dir=base_dir)
    return {
        "config": config,
        "base_dir": base_dir,
    }


@pytest.fixture
def sample_fund_frame() -> pd.DataFrame:
    """Return a sample fund DataFrame for daily flow tests."""
    return pd.DataFrame(
        {
            "fund_code": ["000001", "000002"],
            "fund_name": ["Fund A", "Fund B"],
            "fund_type": ["股票型", "混合型"],
            "scale_billion": [12.0, 8.5],
            "ret_1m": [2.1, 1.5],
            "ret_3m": [5.2, 3.8],
            "ret_6m": [10.1, 7.2],
            "ret_1y": [12.1, 8.2],
            "ret_3y": [30.2, 15.3],
            "ret_5y": [55.5, 20.2],
            "ret_ytd": [3.5, 2.1],
            "ret_since_inception": [150.0, 50.0],
            "mdd_1y": [-8.5, -6.2],
            "mdd_3y": [-15.2, -10.5],
            "sharpe_1y": [1.2, 0.8],
            "sharpe_3y": [1.5, 1.0],
            "rank_pct": [10.5, 25.3],
            "fee": [1.5, 1.2],
            "nav": [2.5, 1.8],
            "manager": ["Manager A", "Manager B"],
            "company": ["Company A", "Company B"],
            "inception_date": ["2020-01-01", "2019-06-15"],
        }
    )


@pytest.fixture
def sample_stock_frame() -> pd.DataFrame:
    """Return a sample stock DataFrame for daily flow tests."""
    return pd.DataFrame(
        {
            "symbol": ["000001", "000002"],
            "stock_name": ["Stock A", "Stock B"],
            "close_price": [10.5, 22.2],
            "pct_change": [1.1, -0.5],
            "volume": [100000, 230000],
        }
    )


@pytest.fixture
def sample_failures_frame() -> pd.DataFrame:
    """Return a sample failures DataFrame for daily flow tests."""
    return pd.DataFrame(
        [
            {
                "asset_type": "fund",
                "symbol": "000003",
                "run_date": "2026-02-11",
                "stage": "fund_rank",
                "error_message": "timeout",
            }
        ]
    )


class TestSerializeConfig:
    """Tests for _serialize_config function."""

    def test_serialize_config_basic(self, run_date) -> None:
        """Test that _serialize_config correctly serializes basic config fields."""
        config = PipelineConfig(run_date=run_date)
        result = _serialize_config(config)

        assert result["run_date"] == "2026-02-11"
        assert result["fund_type"] == "全部"
        assert result["min_scale"] == 1.0
        assert result["enrich_details"] is False
        assert result["ret_1y_min"] is None
        assert result["ret_3y_min"] is None
        assert result["ret_5y_min"] is None
        assert result["limit"] is None
        assert result["workers"] == 4
        assert result["request_interval"] == 0.8
        assert result["request_jitter"] == 0.3
        assert result["base_dir"] == "data"

    def test_serialize_config_with_custom_values(self, tmp_dir, run_date) -> None:
        """Test that _serialize_config correctly serializes custom config values."""
        config = PipelineConfig(
            run_date=run_date,
            fund_type="股票型",
            min_scale=5.0,
            enrich_details=True,
            ret_1y_min=10.0,
            ret_3y_min=30.0,
            ret_5y_min=50.0,
            limit=100,
            workers=8,
            request_interval=1.0,
            request_jitter=0.5,
            base_dir=tmp_dir,
        )
        result = _serialize_config(config)

        assert result["run_date"] == "2026-02-11"
        assert result["fund_type"] == "股票型"
        assert result["min_scale"] == 5.0
        assert result["enrich_details"] is True
        assert result["ret_1y_min"] == 10.0
        assert result["ret_3y_min"] == 30.0
        assert result["ret_5y_min"] == 50.0
        assert result["limit"] == 100
        assert result["workers"] == 8
        assert result["request_interval"] == 1.0
        assert result["request_jitter"] == 0.5
        assert tmp_dir.as_posix() in result["base_dir"] or str(tmp_dir) == result["base_dir"]


class TestDefaultConfigForToday:
    """Tests for default_config_for_today function."""

    def test_default_config_returns_today(self) -> None:
        """Test that default_config_for_today returns a config with today's date."""
        config = default_config_for_today()
        assert config.run_date == date.today()

    def test_default_config_has_defaults(self) -> None:
        """Test that default_config_for_today has expected default values."""
        config = default_config_for_today()
        assert config.fund_type == "全部"
        assert config.min_scale == 1.0
        assert config.enrich_details is False


class TestRunDailyPipeline:
    """Tests for run_daily_pipeline function."""

    def test_run_daily_pipeline_with_both_data(
        self,
        daily_flow_setup,
        sample_fund_frame,
        sample_stock_frame,
    ) -> None:
        """Test run_daily_pipeline with both fund and stock data."""
        config = daily_flow_setup["config"]

        with patch("data_pipeline.flows.daily_flow.ParquetStore") as mock_store_class:
            with patch("data_pipeline.flows.daily_flow.Warehouse") as mock_warehouse_class:
                with patch("data_pipeline.flows.daily_flow.fetch_fund_metrics") as mock_fund:
                    with patch("data_pipeline.flows.daily_flow.fetch_stock_quotes") as mock_stock:
                        with patch("data_pipeline.flows.daily_flow._export_fund_compare_sheet"):
                            with patch("data_pipeline.flows.daily_flow.log"):
                                mock_store = MagicMock()
                                mock_store_class.return_value = mock_store

                                mock_warehouse = MagicMock()
                                mock_warehouse_class.return_value = mock_warehouse

                                mock_fund.return_value = FetchResult(sample_fund_frame, pd.DataFrame())
                                mock_stock.return_value = FetchResult(sample_stock_frame, pd.DataFrame())

                                result = run_daily_pipeline(config)
                                assert mock_fund.call_args.kwargs["workers"] == config.workers

        assert result["fund_rows"] == 2
        assert result["stock_rows"] == 2
        assert result["new_failures"] == 0

        mock_warehouse.init_tables.assert_called_once()
        mock_warehouse.replace_table_from_frame.assert_called()

    def test_run_daily_pipeline_fund_only(
        self,
        daily_flow_setup,
        sample_fund_frame,
    ) -> None:
        """Test run_daily_pipeline with only fund data."""
        config = daily_flow_setup["config"]

        with patch("data_pipeline.flows.daily_flow.ParquetStore") as mock_store_class:
            with patch("data_pipeline.flows.daily_flow.Warehouse") as mock_warehouse_class:
                with patch("data_pipeline.flows.daily_flow.fetch_fund_metrics") as mock_fund:
                    with patch("data_pipeline.flows.daily_flow.fetch_stock_quotes") as mock_stock:
                        with patch("data_pipeline.flows.daily_flow._export_fund_compare_sheet"):
                            with patch("data_pipeline.flows.daily_flow.log"):
                                mock_store = MagicMock()
                                mock_store_class.return_value = mock_store

                                mock_warehouse = MagicMock()
                                mock_warehouse_class.return_value = mock_warehouse

                                mock_fund.return_value = FetchResult(sample_fund_frame, pd.DataFrame())
                                mock_stock.return_value = FetchResult(pd.DataFrame(), pd.DataFrame())

                                result = run_daily_pipeline(config)

        assert result["fund_rows"] == 2
        assert result["stock_rows"] == 0
        assert result["new_failures"] == 0

        # Only fund table should be replaced
        assert mock_warehouse.replace_table_from_frame.call_count == 1

    def test_run_daily_pipeline_stock_only(
        self,
        daily_flow_setup,
        sample_stock_frame,
    ) -> None:
        """Test run_daily_pipeline with only stock data."""
        config = daily_flow_setup["config"]

        with patch("data_pipeline.flows.daily_flow.ParquetStore") as mock_store_class:
            with patch("data_pipeline.flows.daily_flow.Warehouse") as mock_warehouse_class:
                with patch("data_pipeline.flows.daily_flow.fetch_fund_metrics") as mock_fund:
                    with patch("data_pipeline.flows.daily_flow.fetch_stock_quotes") as mock_stock:
                        with patch("data_pipeline.flows.daily_flow.log"):
                            mock_store = MagicMock()
                            mock_store_class.return_value = mock_store

                            mock_warehouse = MagicMock()
                            mock_warehouse_class.return_value = mock_warehouse

                            mock_fund.return_value = FetchResult(pd.DataFrame(), pd.DataFrame())
                            mock_stock.return_value = FetchResult(sample_stock_frame, pd.DataFrame())

                            result = run_daily_pipeline(config)

        assert result["fund_rows"] == 0
        assert result["stock_rows"] == 2
        assert result["new_failures"] == 0

        # Only stock table should be replaced
        assert mock_warehouse.replace_table_from_frame.call_count == 1

    def test_run_daily_pipeline_empty_data(self, daily_flow_setup) -> None:
        """Test run_daily_pipeline with no data."""
        config = daily_flow_setup["config"]

        with patch("data_pipeline.flows.daily_flow.ParquetStore") as mock_store_class:
            with patch("data_pipeline.flows.daily_flow.Warehouse") as mock_warehouse_class:
                with patch("data_pipeline.flows.daily_flow.fetch_fund_metrics") as mock_fund:
                    with patch("data_pipeline.flows.daily_flow.fetch_stock_quotes") as mock_stock:
                        with patch("data_pipeline.flows.daily_flow.log"):
                            mock_store = MagicMock()
                            mock_store_class.return_value = mock_store

                            mock_warehouse = MagicMock()
                            mock_warehouse_class.return_value = mock_warehouse

                            mock_fund.return_value = FetchResult(pd.DataFrame(), pd.DataFrame())
                            mock_stock.return_value = FetchResult(pd.DataFrame(), pd.DataFrame())

                            result = run_daily_pipeline(config)

        assert result["fund_rows"] == 0
        assert result["stock_rows"] == 0
        assert result["new_failures"] == 0

        # No tables should be replaced
        mock_warehouse.replace_table_from_frame.assert_not_called()
        mock_store.write.assert_not_called()

    def test_run_daily_pipeline_with_failures(
        self,
        daily_flow_setup,
        sample_fund_frame,
        sample_stock_frame,
        sample_failures_frame,
    ) -> None:
        """Test run_daily_pipeline handles failures correctly."""
        config = daily_flow_setup["config"]

        stock_failures = pd.DataFrame(
            [
                {
                    "asset_type": "stock",
                    "symbol": "000003",
                    "run_date": "2026-02-11",
                    "stage": "stock_spot",
                    "error_message": "network error",
                }
            ]
        )

        with patch("data_pipeline.flows.daily_flow.ParquetStore") as mock_store_class:
            with patch("data_pipeline.flows.daily_flow.Warehouse") as mock_warehouse_class:
                with patch("data_pipeline.flows.daily_flow.fetch_fund_metrics") as mock_fund:
                    with patch("data_pipeline.flows.daily_flow.fetch_stock_quotes") as mock_stock:
                        with patch("data_pipeline.flows.daily_flow._export_fund_compare_sheet"):
                            with patch("data_pipeline.flows.daily_flow.log"):
                                mock_store = MagicMock()
                                mock_store_class.return_value = mock_store

                                mock_warehouse = MagicMock()
                                mock_warehouse_class.return_value = mock_warehouse

                                mock_fund.return_value = FetchResult(sample_fund_frame, sample_failures_frame)
                                mock_stock.return_value = FetchResult(sample_stock_frame, stock_failures)

                                result = run_daily_pipeline(config)

        assert result["fund_rows"] == 2
        assert result["stock_rows"] == 2
        assert result["new_failures"] == 2  # 1 fund failure + 1 stock failure

        mock_warehouse.append_failures.assert_called_once()

    def test_run_daily_pipeline_creates_report(
        self,
        daily_flow_setup,
        sample_fund_frame,
        sample_stock_frame,
    ) -> None:
        """Test run_daily_pipeline creates fetch report."""
        config = daily_flow_setup["config"]

        with patch("data_pipeline.flows.daily_flow.ParquetStore") as mock_store_class:
            with patch("data_pipeline.flows.daily_flow.Warehouse") as mock_warehouse_class:
                with patch("data_pipeline.flows.daily_flow.fetch_fund_metrics") as mock_fund:
                    with patch("data_pipeline.flows.daily_flow.fetch_stock_quotes") as mock_stock:
                        with patch("data_pipeline.flows.daily_flow._export_fund_compare_sheet"):
                            with patch("data_pipeline.flows.daily_flow.log"):
                                mock_store = MagicMock()
                                mock_store_class.return_value = mock_store

                                mock_warehouse = MagicMock()
                                mock_warehouse_class.return_value = mock_warehouse

                                mock_fund.return_value = FetchResult(sample_fund_frame, pd.DataFrame())
                                mock_stock.return_value = FetchResult(sample_stock_frame, pd.DataFrame())

                                run_daily_pipeline(config)

        report_path = Path("reports") / "daily" / "2026-02-11" / "fetch_report.json"
        assert report_path.exists()

        with open(report_path, encoding="utf-8") as f:
            report = json.load(f)

        assert "config" in report
        assert "report" in report
        assert report["report"]["fund_rows"] == 2
        assert report["report"]["stock_rows"] == 2


class TestExportFundCompareSheet:
    """Tests for _export_fund_compare_sheet function."""

    def test_export_fund_compare_sheet_creates_excel(
        self,
        tmp_dir,
        sample_fund_frame,
    ) -> None:
        """Test that _export_fund_compare_sheet creates an Excel file."""
        output_path = tmp_dir / "data" / "全部基金比较数据_20260211.xlsx"

        with patch("data_pipeline.flows.daily_flow.Path") as mock_path_class:
            # Make Path("data") return our tmp_dir based path
            def path_side_effect(arg):
                if arg == "data":
                    return tmp_dir / "data"
                return Path(arg)

            mock_path_class.side_effect = path_side_effect

            _export_fund_compare_sheet(sample_fund_frame, run_date="2026-02-11", fund_type="全部")

        # Verify file was created
        expected_path = tmp_dir / "data" / "全部基金比较数据_20260211.xlsx"
        assert expected_path.exists()

    def test_export_fund_compare_sheet_with_partial_columns(self, tmp_dir) -> None:
        """Test export with only partial columns available."""
        partial_frame = pd.DataFrame(
            {
                "fund_code": ["000001"],
                "fund_name": ["Fund A"],
                "ret_1y": [12.1],
                # Missing many optional columns
            }
        )

        with patch("data_pipeline.flows.daily_flow.Path") as mock_path_class:
            def path_side_effect(arg):
                if arg == "data":
                    return tmp_dir / "data"
                return Path(arg)

            mock_path_class.side_effect = path_side_effect

            _export_fund_compare_sheet(partial_frame, run_date="2026-02-11", fund_type="股票型")

        expected_path = tmp_dir / "data" / "股票型基金比较数据_20260211.xlsx"
        assert expected_path.exists()

    def test_export_fund_compare_sheet_empty_frame(self, tmp_dir) -> None:
        """Test export with empty DataFrame."""
        empty_frame = pd.DataFrame()

        with patch("data_pipeline.flows.daily_flow.Path") as mock_path_class:
            def path_side_effect(arg):
                if arg == "data":
                    return tmp_dir / "data"
                return Path(arg)

            mock_path_class.side_effect = path_side_effect

            _export_fund_compare_sheet(empty_frame, run_date="2026-02-11", fund_type="混合型")

        expected_path = tmp_dir / "data" / "混合型基金比较数据_20260211.xlsx"
        assert expected_path.exists()

    def test_export_fund_compare_sheet_column_mapping(self, tmp_dir) -> None:
        """Test that columns are correctly renamed to Chinese."""
        frame = pd.DataFrame(
            {
                "fund_code": ["000001"],
                "fund_name": ["Fund A"],
                "fund_type": ["股票型"],
                "scale_billion": [10.0],
                "ret_1y": [12.1],
            }
        )

        with patch("data_pipeline.flows.daily_flow.Path") as mock_path_class:
            def path_side_effect(arg):
                if arg == "data":
                    return tmp_dir / "data"
                return Path(arg)

            mock_path_class.side_effect = path_side_effect

            _export_fund_compare_sheet(frame, run_date="2026-02-11", fund_type="股票型")

        # Read back and verify column names
        expected_path = tmp_dir / "data" / "股票型基金比较数据_20260211.xlsx"
        result_df = pd.read_excel(expected_path)

        assert "基金代码" in result_df.columns
        assert "基金简称" in result_df.columns
        assert "基金类型" in result_df.columns
        assert "基金规模(亿)" in result_df.columns
        assert "近1年收益率" in result_df.columns
