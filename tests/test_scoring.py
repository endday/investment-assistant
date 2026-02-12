"""Tests for fund and stock scoring."""

from __future__ import annotations

import pandas as pd

from analysis_engine.scoring import score_funds, score_stocks


def test_fund_score_stability(sample_fund_df) -> None:
    """Test that fund scoring produces stable results."""
    first = score_funds(sample_fund_df)
    second = score_funds(sample_fund_df)
    assert first["fund_code"].tolist() == second["fund_code"].tolist()
    assert first["score_total"].tolist() == second["score_total"].tolist()


def test_stock_score_stability(sample_stock_df) -> None:
    """Test that stock scoring produces stable results."""
    first = score_stocks(sample_stock_df)
    second = score_stocks(sample_stock_df)
    assert first["symbol"].tolist() == second["symbol"].tolist()
    assert first["score_total"].tolist() == second["score_total"].tolist()


def test_fund_score_empty_dataframe() -> None:
    """Test that empty fund DataFrame returns empty result."""
    import pandas as pd

    empty_df = pd.DataFrame()
    result = score_funds(empty_df)
    assert result.empty


def test_stock_score_empty_dataframe() -> None:
    """Test that empty stock DataFrame returns empty result."""
    import pandas as pd

    empty_df = pd.DataFrame()
    result = score_stocks(empty_df)
    assert result.empty


def test_fund_contributions_sum_to_total(sample_fund_df) -> None:
    """Test that fund contribution columns sum to total score."""
    result = score_funds(sample_fund_df)
    contrib_cols = [c for c in result.columns if c.startswith("contrib_")]
    assert contrib_cols
    summed = result[contrib_cols].sum(axis=1).round(2)
    pd.testing.assert_series_equal(summed, result["score_total"], check_names=False)


def test_stock_contributions_sum_to_total(sample_stock_df) -> None:
    """Test that stock contribution columns sum to total score."""
    result = score_stocks(sample_stock_df)
    contrib_cols = [c for c in result.columns if c.startswith("contrib_")]
    assert contrib_cols == ["contrib_pct_change", "contrib_volume"]
    summed = result[contrib_cols].sum(axis=1).round(2)
    pd.testing.assert_series_equal(summed, result["score_total"], check_names=False)
