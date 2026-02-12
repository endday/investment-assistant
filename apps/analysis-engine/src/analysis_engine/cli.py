"""Analysis engine CLI."""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from analysis_engine.config import get_profile
from analysis_engine.reporting import export_daily_reports
from analysis_engine.scoring import load_daily_data, score_funds, score_stocks


def build_parser() -> argparse.ArgumentParser:
    """Build argument parser for analysis engine."""
    parser = argparse.ArgumentParser(description="Analysis engine")
    parser.add_argument("--date", type=str, default=datetime.today().strftime("%Y-%m-%d"), help="Run date")
    parser.add_argument("--db", type=str, default="data/warehouse/fund_picker.duckdb", help="DuckDB path")
    parser.add_argument("--top", type=int, default=20, help="Top N")
    parser.add_argument(
        "--profile",
        type=str,
        default="default",
        help="Scoring profile (default, conservative, aggressive, balanced)",
    )
    return parser


def run_from_args(argv: list[str] | None = None) -> dict[str, str]:
    """Run analysis from command line arguments.

    Args:
        argv: Command line arguments. If None, uses sys.argv.

    Returns:
        Dictionary with output file paths.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    db_file = Path(args.db)
    if not db_file.exists():
        raise FileNotFoundError(f"DuckDB not found: {db_file}")

    # Load scoring profile
    profile = get_profile(args.profile)

    fund_df, stock_df = load_daily_data(str(db_file), args.date)
    scored_funds = score_funds(fund_df, profile=profile)
    scored_stocks = score_stocks(stock_df, profile=profile)
    return export_daily_reports(args.date, scored_funds, scored_stocks, top_n=args.top)
