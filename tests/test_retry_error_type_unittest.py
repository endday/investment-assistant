from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path
import shutil
from uuid import uuid4
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "data-pipeline" / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from data_pipeline.config import PipelineConfig
from data_pipeline.flows.retry_flow import run_retry_failures
from data_pipeline.storage.warehouse import ErrorType, Warehouse, classify_error_message
from data_pipeline.tasks.common import FetchResult


class TestRetryErrorType(unittest.TestCase):
    def test_classify_error_message(self) -> None:
        self.assertEqual(classify_error_message("Read timed out"), ErrorType.TIMEOUT)
        self.assertEqual(classify_error_message("429 too many requests"), ErrorType.RATE_LIMIT)
        self.assertEqual(classify_error_message("network unreachable"), ErrorType.NETWORK_ERROR)
        self.assertEqual(classify_error_message("json parse error"), ErrorType.DATA_ERROR)
        self.assertEqual(classify_error_message("other"), ErrorType.UNKNOWN)

    def test_retry_flow_filters_by_error_type(self) -> None:
        base_dir = Path("data") / f"tmp_unittest_{uuid4().hex}"
        try:
            base_dir.mkdir(parents=True, exist_ok=True)
            config = PipelineConfig(run_date=date(2026, 2, 11), base_dir=base_dir)
            warehouse = Warehouse(config.warehouse_path)
            warehouse.init_tables()
            warehouse.append_failures(
                pd.DataFrame(
                    [
                        {
                            "asset_type": "stock",
                            "symbol": "A_SHARE",
                            "run_date": "2026-02-11",
                            "stage": "stock_spot",
                            "error_message": "request timeout",
                        },
                        {
                            "asset_type": "fund",
                            "symbol": "全部",
                            "run_date": "2026-02-11",
                            "stage": "fund_rank",
                            "error_message": "json parse error",
                        },
                    ]
                )
            )

            stock_frame = pd.DataFrame(
                [
                    {
                        "symbol": "000001",
                        "stock_name": "A",
                        "run_date": "2026-02-11",
                        "close_price": 10.0,
                        "pct_change": 0.1,
                        "volume": 1000.0,
                        "source": "akshare",
                        "fetch_status": "ok",
                    }
                ]
            )

            with patch("data_pipeline.flows.retry_flow.fetch_stock_quotes") as mock_stock:
                with patch("data_pipeline.flows.retry_flow.fetch_fund_metrics") as mock_fund:
                    mock_stock.return_value = FetchResult(stock_frame, pd.DataFrame())
                    mock_fund.return_value = FetchResult(pd.DataFrame(), pd.DataFrame())

                    result = run_retry_failures(
                        config,
                        max_items=100,
                        retry_error_types=[ErrorType.TIMEOUT],
                    )

            self.assertEqual(result["retry_hit_count"], 1)
            self.assertEqual(result["resolved"], 1)
            self.assertEqual(result["retried_failed"], 0)
            mock_stock.assert_called_once()
            mock_fund.assert_not_called()
        finally:
            shutil.rmtree(base_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
