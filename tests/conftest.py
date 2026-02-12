"""Shared pytest fixtures for fund-ai-picker tests."""

from __future__ import annotations

import sys
import tempfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

# Ensure source paths are on sys.path
ROOT = Path(__file__).resolve().parents[1]
for p in [
    str(ROOT / "apps" / "data-pipeline" / "src"),
    str(ROOT / "apps" / "analysis-engine" / "src"),
]:
    if p not in sys.path:
        sys.path.insert(0, p)


@pytest.fixture
def tmp_dir():
    """Create a temporary directory that is cleaned up after the test."""
    with tempfile.TemporaryDirectory() as tmp:
        yield Path(tmp)


@pytest.fixture
def sample_fund_df() -> pd.DataFrame:
    """Return a sample fund DataFrame for testing."""
    return pd.DataFrame(
        {
            "fund_code": ["000001", "000002", "000003"],
            "fund_name": ["Fund A", "Fund B", "Fund C"],
            "ret_1y": [12.1, 8.2, 3.5],
            "ret_3y": [30.2, 15.3, 5.1],
            "ret_5y": [55.5, 20.2, 8.8],
            "ret_since_inception": [150.0, 50.0, 10.0],
            "scale_billion": [12.0, 8.5, 3.2],
        }
    )


@pytest.fixture
def sample_stock_df() -> pd.DataFrame:
    """Return a sample stock DataFrame for testing."""
    return pd.DataFrame(
        {
            "symbol": ["000001", "000002", "000003"],
            "stock_name": ["Stock A", "Stock B", "Stock C"],
            "close_price": [10.5, 22.2, 15.0],
            "pct_change": [1.1, -0.5, 2.3],
            "volume": [100000, 230000, 150000],
        }
    )


@pytest.fixture
def quality_ok_fund_df() -> pd.DataFrame:
    """Return a fund DataFrame that passes quality checks."""
    return pd.DataFrame(
        {
            "ret_1y": [10.1, 5.2],
            "ret_3y": [23.3, 18.1],
            "scale_billion": [12.0, 8.5],
        }
    )


@pytest.fixture
def quality_ok_stock_df() -> pd.DataFrame:
    """Return a stock DataFrame that passes quality checks."""
    return pd.DataFrame(
        {
            "close_price": [10.5, 22.2],
            "pct_change": [1.1, -0.5],
            "volume": [100000, 230000],
        }
    )


@pytest.fixture
def empty_fund_df() -> pd.DataFrame:
    """Return an empty fund DataFrame with expected columns."""
    return pd.DataFrame(columns=["ret_1y", "ret_3y", "scale_billion"])


@pytest.fixture
def empty_stock_df() -> pd.DataFrame:
    """Return an empty stock DataFrame with expected columns."""
    return pd.DataFrame(columns=["close_price", "pct_change", "volume"])


@pytest.fixture
def run_date() -> date:
    """Return a fixed run date for tests."""
    return date(2026, 2, 11)


@pytest.fixture
def mock_ak_fund_rank():
    """Mock akshare fund rank API."""
    with patch("data_pipeline.tasks.fund_tasks.ak.fund_open_fund_rank_em") as mock:
        yield mock


@pytest.fixture
def mock_ak_fund_basic():
    """Mock akshare fund basic info API."""
    with patch("data_pipeline.tasks.fund_tasks.ak.fund_individual_basic_info_xq") as mock:
        yield mock


@pytest.fixture
def mock_ak_stock_spot():
    """Mock akshare stock spot API."""
    with patch("data_pipeline.tasks.stock_tasks.ak.stock_zh_a_spot_em") as mock:
        yield mock


@pytest.fixture
def mock_throttle_sleep():
    """Mock throttle_sleep to avoid delays in tests."""
    with patch("data_pipeline.tasks.fund_tasks.throttle_sleep"):
        with patch("data_pipeline.tasks.stock_tasks.throttle_sleep"):
            yield
