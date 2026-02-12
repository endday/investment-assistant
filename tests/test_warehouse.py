"""Tests for warehouse storage operations."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from data_pipeline.storage.warehouse import Warehouse


@pytest.fixture
def warehouse(tmp_dir) -> Warehouse:
    """Create a warehouse with initialized tables."""
    db_path = tmp_dir / "warehouse" / "fund_picker.duckdb"
    wh = Warehouse(db_path)
    wh.init_tables()
    return wh


def test_append_failures_and_fetch_pending(warehouse) -> None:
    """Test that failures can be appended and fetched."""
    failures = pd.DataFrame(
        [
            {
                "asset_type": "fund",
                "symbol": "000001",
                "run_date": "2026-02-11",
                "stage": "fund_basic_info",
                "error_message": "timeout",
            },
            {
                "asset_type": "stock",
                "symbol": "A_SHARE",
                "run_date": "2026-02-11",
                "stage": "stock_spot",
                "error_message": "empty spot",
            },
        ]
    )
    warehouse.append_failures(failures)
    pending = warehouse.fetch_pending_failures(run_date="2026-02-11", limit=10)
    assert len(pending) == 2
    assert "failure_id" in pending.columns
    assert pending["failure_id"].notna().all()


def test_mark_resolved_and_increase_retry_count(warehouse) -> None:
    """Test that failures can be marked resolved and retry count increased."""
    failures = pd.DataFrame(
        [
            {
                "asset_type": "fund",
                "symbol": "000002",
                "run_date": "2026-02-11",
                "stage": "fund_rank",
                "error_message": "network error",
            }
        ]
    )
    warehouse.append_failures(failures)
    pending = warehouse.fetch_pending_failures(run_date="2026-02-11", limit=10)
    failure_id = str(pending.iloc[0]["failure_id"])

    warehouse.increase_retry_count([failure_id])
    with warehouse._connect() as con:  # noqa: SLF001
        row = con.execute(
            "SELECT retry_count, last_retry_at FROM fetch_failures WHERE failure_id = ?",
            [failure_id],
        ).fetchone()
    assert row is not None
    assert int(row[0]) == 1
    assert row[1] is not None

    warehouse.mark_failures_resolved([failure_id])
    remaining = warehouse.fetch_pending_failures(run_date="2026-02-11", limit=10)
    assert remaining.empty
