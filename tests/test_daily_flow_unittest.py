from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "data-pipeline" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from data_pipeline.config import PipelineConfig
from data_pipeline.flows.daily_flow import run_daily_pipeline
from data_pipeline.tasks.common import FetchResult


class TestDailyFlowConcurrency(unittest.TestCase):
    def setUp(self) -> None:
        self.config = PipelineConfig(
            run_date=date(2026, 2, 11),
            workers=4,
            base_dir=Path("data"),
        )

    @patch("data_pipeline.flows.daily_flow.log")
    @patch("data_pipeline.flows.daily_flow._export_fund_compare_sheet")
    @patch("data_pipeline.flows.daily_flow.fetch_stock_quotes")
    @patch("data_pipeline.flows.daily_flow.fetch_fund_metrics")
    @patch("data_pipeline.flows.daily_flow.Warehouse")
    @patch("data_pipeline.flows.daily_flow.ParquetStore")
    def test_workers_share_global_limiter(
        self,
        mock_store_cls: MagicMock,
        mock_warehouse_cls: MagicMock,
        mock_fund_fetch: MagicMock,
        mock_stock_fetch: MagicMock,
        _mock_export: MagicMock,
        _mock_log: MagicMock,
    ) -> None:
        mock_store_cls.return_value = MagicMock()
        mock_warehouse_cls.return_value = MagicMock()
        mock_fund_fetch.return_value = FetchResult(pd.DataFrame(), pd.DataFrame())
        mock_stock_fetch.return_value = FetchResult(pd.DataFrame(), pd.DataFrame())

        run_daily_pipeline(self.config)

        fund_limiter = mock_fund_fetch.call_args.kwargs["rate_limiter"]
        stock_limiter = mock_stock_fetch.call_args.kwargs["rate_limiter"]
        self.assertIsNotNone(fund_limiter)
        self.assertIs(fund_limiter, stock_limiter)

    @patch("data_pipeline.flows.daily_flow.log")
    @patch("data_pipeline.flows.daily_flow._export_fund_compare_sheet")
    @patch("data_pipeline.flows.daily_flow.fetch_stock_quotes")
    @patch("data_pipeline.flows.daily_flow.fetch_fund_metrics")
    @patch("data_pipeline.flows.daily_flow.Warehouse")
    @patch("data_pipeline.flows.daily_flow.ParquetStore")
    def test_failure_is_isolated_in_parallel(
        self,
        mock_store_cls: MagicMock,
        mock_warehouse_cls: MagicMock,
        mock_fund_fetch: MagicMock,
        mock_stock_fetch: MagicMock,
        _mock_export: MagicMock,
        _mock_log: MagicMock,
    ) -> None:
        mock_store = MagicMock()
        mock_store_cls.return_value = mock_store
        mock_warehouse = MagicMock()
        mock_warehouse_cls.return_value = mock_warehouse

        mock_fund_fetch.side_effect = RuntimeError("fund failed")
        mock_stock_fetch.return_value = FetchResult(
            pd.DataFrame(
                [
                    {
                        "symbol": "000001",
                        "stock_name": "A",
                        "close_price": 1.0,
                        "pct_change": 0.1,
                        "volume": 100,
                        "run_date": "2026-02-11",
                        "source": "akshare",
                        "fetch_status": "ok",
                    }
                ]
            ),
            pd.DataFrame(),
        )

        result = run_daily_pipeline(self.config)
        self.assertEqual(result["fund_rows"], 0)
        self.assertEqual(result["stock_rows"], 1)
        self.assertEqual(result["new_failures"], 1)
        mock_warehouse.append_failures.assert_called_once()


if __name__ == "__main__":
    unittest.main()
