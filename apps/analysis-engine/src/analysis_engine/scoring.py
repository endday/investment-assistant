"""Fund and stock scoring functions."""

from __future__ import annotations

import duckdb
import pandas as pd

from analysis_engine.config import ScoringProfile, get_profile

# Default weights for backward compatibility
DEFAULT_FUND_WEIGHTS = {
    "ret_1y": 0.35,
    "ret_3y": 0.35,
    "ret_5y": 0.20,
    "ret_since_inception": 0.10,
}

DEFAULT_STOCK_WEIGHTS = {
    "pct_change": 0.7,
    "volume": 0.3,
}


def _normalized(series: pd.Series) -> pd.Series:
    min_val, max_val = series.min(), series.max()
    if pd.isna(min_val) or pd.isna(max_val) or min_val == max_val:
        return pd.Series([50.0] * len(series), index=series.index)
    return 100 * (series - min_val) / (max_val - min_val)


def score_funds(
    frame: pd.DataFrame,
    weights: dict[str, float] | None = None,
    profile: str | ScoringProfile | None = None,
) -> pd.DataFrame:
    """Score funds based on return metrics.

    Args:
        frame: DataFrame with fund metrics.
        weights: Optional weight dictionary. Overrides profile if provided.
        profile: Optional profile name or ScoringProfile instance.

    Returns:
        DataFrame with score_total column, sorted descending.
    """
    if frame.empty:
        return frame

    # Determine weights: explicit weights > profile > default
    if weights is None:
        if isinstance(profile, str):
            scoring_profile = get_profile(profile)
            weights = scoring_profile.fund_weights
        elif isinstance(profile, ScoringProfile):
            weights = profile.fund_weights
        else:
            weights = DEFAULT_FUND_WEIGHTS

    scored = frame.copy()
    numeric_cols = ["ret_1y", "ret_3y", "ret_5y", "ret_since_inception"]
    for col in numeric_cols:
        scored[col] = pd.to_numeric(scored[col], errors="coerce")

    score = pd.Series([0.0] * len(scored), index=scored.index)
    for col, weight in weights.items():
        contrib_col = f"contrib_{col}"
        if col not in scored.columns:
            scored[contrib_col] = 0.0
            continue
        norm = _normalized(scored[col])
        contribution = norm.fillna(0) * weight
        scored[contrib_col] = contribution.round(2)
        score += contribution

    scored["score_total"] = score.round(2)
    return scored.sort_values("score_total", ascending=False)


def score_stocks(
    frame: pd.DataFrame,
    weights: dict[str, float] | None = None,
    profile: str | ScoringProfile | None = None,
) -> pd.DataFrame:
    """Score stocks based on price change and volume.

    Args:
        frame: DataFrame with stock quotes.
        weights: Optional weight dictionary. Overrides profile if provided.
        profile: Optional profile name or ScoringProfile instance.

    Returns:
        DataFrame with score_total column, sorted descending.
    """
    if frame.empty:
        return frame

    # Determine weights: explicit weights > profile > default
    if weights is None:
        if isinstance(profile, str):
            scoring_profile = get_profile(profile)
            weights = scoring_profile.stock_weights
        elif isinstance(profile, ScoringProfile):
            weights = profile.stock_weights
        else:
            weights = DEFAULT_STOCK_WEIGHTS

    scored = frame.copy()
    scored["pct_change"] = pd.to_numeric(scored["pct_change"], errors="coerce")
    scored["volume"] = pd.to_numeric(scored["volume"], errors="coerce")

    chg_norm = _normalized(scored["pct_change"])
    vol_norm = _normalized(scored["volume"])

    # Calculate weighted score
    chg_weight = weights.get("pct_change", 0.7)
    vol_weight = weights.get("volume", 0.3)

    scored["contrib_pct_change"] = (chg_weight * chg_norm).round(2)
    scored["contrib_volume"] = (vol_weight * vol_norm).round(2)
    scored["score_total"] = (scored["contrib_pct_change"] + scored["contrib_volume"]).round(2)
    return scored.sort_values("score_total", ascending=False)


def load_daily_data(db_path: str, run_date: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load daily fund and stock data from DuckDB.

    Args:
        db_path: Path to DuckDB database.
        run_date: Run date in YYYY-MM-DD format.

    Returns:
        Tuple of (fund_df, stock_df).
    """
    with duckdb.connect(db_path) as con:
        fund_df = con.execute(
            "SELECT * FROM fund_metrics_daily WHERE run_date = ?",
            [run_date],
        ).fetch_df()
        stock_df = con.execute(
            "SELECT * FROM stock_quotes_daily WHERE run_date = ?",
            [run_date],
        ).fetch_df()
    return fund_df, stock_df
