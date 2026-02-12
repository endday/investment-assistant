"""Tests for analysis engine CLI."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from analysis_engine.cli import build_parser, run_from_args


class TestBuildParser:
    """Tests for build_parser function."""

    def test_default_date_is_today(self):
        """Test that default date is today's date."""
        parser = build_parser()
        args = parser.parse_args([])
        expected_date = datetime.today().strftime("%Y-%m-%d")
        assert args.date == expected_date

    def test_default_db_path(self):
        """Test that default db path is set correctly."""
        parser = build_parser()
        args = parser.parse_args([])
        assert args.db == "data/warehouse/fund_picker.duckdb"

    def test_default_top_is_20(self):
        """Test that default top_n is 20."""
        parser = build_parser()
        args = parser.parse_args([])
        assert args.top == 20

    def test_default_profile_is_default(self):
        """Test that default profile is 'default'."""
        parser = build_parser()
        args = parser.parse_args([])
        assert args.profile == "default"

    def test_custom_date(self):
        """Test custom date argument."""
        parser = build_parser()
        args = parser.parse_args(["--date", "2026-02-11"])
        assert args.date == "2026-02-11"

    def test_custom_db(self):
        """Test custom db argument."""
        parser = build_parser()
        args = parser.parse_args(["--db", "/custom/path/db.duckdb"])
        assert args.db == "/custom/path/db.duckdb"

    def test_custom_top(self):
        """Test custom top argument."""
        parser = build_parser()
        args = parser.parse_args(["--top", "50"])
        assert args.top == 50

    def test_custom_profile(self):
        """Test custom profile argument."""
        parser = build_parser()
        args = parser.parse_args(["--profile", "conservative"])
        assert args.profile == "conservative"

    def test_multiple_arguments(self):
        """Test multiple arguments together."""
        parser = build_parser()
        args = parser.parse_args([
            "--date", "2026-02-11",
            "--db", "/path/to/db.duckdb",
            "--top", "30",
            "--profile", "aggressive",
        ])
        assert args.date == "2026-02-11"
        assert args.db == "/path/to/db.duckdb"
        assert args.top == 30
        assert args.profile == "aggressive"


class TestRunFromArgs:
    """Tests for run_from_args function."""

    def test_raises_file_not_found_when_db_missing(self, tmp_dir):
        """Test FileNotFoundError when database file does not exist."""
        non_existent_db = tmp_dir / "non_existent.duckdb"
        with pytest.raises(FileNotFoundError) as exc_info:
            run_from_args(["--db", str(non_existent_db), "--date", "2026-02-11"])
        assert "DuckDB not found" in str(exc_info.value)

    @patch("analysis_engine.cli.export_daily_reports")
    @patch("analysis_engine.cli.score_stocks")
    @patch("analysis_engine.cli.score_funds")
    @patch("analysis_engine.cli.load_daily_data")
    @patch("analysis_engine.cli.get_profile")
    def test_run_from_args_normal_flow(
        self,
        mock_get_profile,
        mock_load_daily_data,
        mock_score_funds,
        mock_score_stocks,
        mock_export_daily_reports,
        tmp_dir,
        sample_fund_df,
        sample_stock_df,
    ):
        """Test normal execution flow with all dependencies mocked."""
        # Create a dummy db file
        db_file = tmp_dir / "test.duckdb"
        db_file.touch()

        # Setup mocks
        mock_profile = {"name": "default"}
        mock_get_profile.return_value = mock_profile
        mock_load_daily_data.return_value = (sample_fund_df, sample_stock_df)
        mock_score_funds.return_value = sample_fund_df.assign(score_total=[100, 80, 60])
        mock_score_stocks.return_value = sample_stock_df.assign(score_total=[90, 70, 50])
        mock_export_daily_reports.return_value = {
            "fund_csv": "reports/daily/2026-02-11/fund_candidates.csv",
            "stock_csv": "reports/daily/2026-02-11/stock_candidates.csv",
            "summary_md": "reports/daily/2026-02-11/summary.md",
        }

        result = run_from_args([
            "--db", str(db_file),
            "--date", "2026-02-11",
            "--top", "10",
            "--profile", "default",
        ])

        # Verify mocks were called correctly
        mock_get_profile.assert_called_once_with("default")
        mock_load_daily_data.assert_called_once_with(str(db_file), "2026-02-11")
        mock_score_funds.assert_called_once_with(sample_fund_df, profile=mock_profile)
        mock_score_stocks.assert_called_once_with(sample_stock_df, profile=mock_profile)
        mock_export_daily_reports.assert_called_once()

        # Check result
        assert "fund_csv" in result
        assert "stock_csv" in result
        assert "summary_md" in result

    @patch("analysis_engine.cli.export_daily_reports")
    @patch("analysis_engine.cli.score_stocks")
    @patch("analysis_engine.cli.score_funds")
    @patch("analysis_engine.cli.load_daily_data")
    @patch("analysis_engine.cli.get_profile")
    def test_run_from_args_with_conservative_profile(
        self,
        mock_get_profile,
        mock_load_daily_data,
        mock_score_funds,
        mock_score_stocks,
        mock_export_daily_reports,
        tmp_dir,
        sample_fund_df,
        sample_stock_df,
    ):
        """Test execution with conservative profile."""
        db_file = tmp_dir / "test.duckdb"
        db_file.touch()

        mock_profile = {"name": "conservative"}
        mock_get_profile.return_value = mock_profile
        mock_load_daily_data.return_value = (sample_fund_df, sample_stock_df)
        mock_score_funds.return_value = sample_fund_df.assign(score_total=[100, 80, 60])
        mock_score_stocks.return_value = sample_stock_df.assign(score_total=[90, 70, 50])
        mock_export_daily_reports.return_value = {
            "fund_csv": "reports/daily/2026-02-11/fund_candidates.csv",
            "stock_csv": "reports/daily/2026-02-11/stock_candidates.csv",
            "summary_md": "reports/daily/2026-02-11/summary.md",
        }

        run_from_args([
            "--db", str(db_file),
            "--date", "2026-02-11",
            "--profile", "conservative",
        ])

        mock_get_profile.assert_called_once_with("conservative")

    @patch("analysis_engine.cli.export_daily_reports")
    @patch("analysis_engine.cli.score_stocks")
    @patch("analysis_engine.cli.score_funds")
    @patch("analysis_engine.cli.load_daily_data")
    @patch("analysis_engine.cli.get_profile")
    def test_run_from_args_with_custom_top_n(
        self,
        mock_get_profile,
        mock_load_daily_data,
        mock_score_funds,
        mock_score_stocks,
        mock_export_daily_reports,
        tmp_dir,
        sample_fund_df,
        sample_stock_df,
    ):
        """Test execution with custom top_n value."""
        db_file = tmp_dir / "test.duckdb"
        db_file.touch()

        mock_profile = {"name": "default"}
        mock_get_profile.return_value = mock_profile
        mock_load_daily_data.return_value = (sample_fund_df, sample_stock_df)
        mock_score_funds.return_value = sample_fund_df.assign(score_total=[100, 80, 60])
        mock_score_stocks.return_value = sample_stock_df.assign(score_total=[90, 70, 50])
        mock_export_daily_reports.return_value = {
            "fund_csv": "reports/daily/2026-02-11/fund_candidates.csv",
            "stock_csv": "reports/daily/2026-02-11/stock_candidates.csv",
            "summary_md": "reports/daily/2026-02-11/summary.md",
        }

        run_from_args([
            "--db", str(db_file),
            "--date", "2026-02-11",
            "--top", "50",
        ])

        # Verify top_n was passed to export_daily_reports
        call_args = mock_export_daily_reports.call_args
        assert call_args[1]["top_n"] == 50

    @patch("analysis_engine.cli.export_daily_reports")
    @patch("analysis_engine.cli.score_stocks")
    @patch("analysis_engine.cli.score_funds")
    @patch("analysis_engine.cli.load_daily_data")
    @patch("analysis_engine.cli.get_profile")
    def test_run_from_args_with_empty_dataframes(
        self,
        mock_get_profile,
        mock_load_daily_data,
        mock_score_funds,
        mock_score_stocks,
        mock_export_daily_reports,
        tmp_dir,
    ):
        """Test execution with empty dataframes."""
        db_file = tmp_dir / "test.duckdb"
        db_file.touch()

        empty_fund_df = pd.DataFrame()
        empty_stock_df = pd.DataFrame()

        mock_profile = {"name": "default"}
        mock_get_profile.return_value = mock_profile
        mock_load_daily_data.return_value = (empty_fund_df, empty_stock_df)
        mock_score_funds.return_value = empty_fund_df
        mock_score_stocks.return_value = empty_stock_df
        mock_export_daily_reports.return_value = {
            "fund_csv": "reports/daily/2026-02-11/fund_candidates.csv",
            "stock_csv": "reports/daily/2026-02-11/stock_candidates.csv",
            "summary_md": "reports/daily/2026-02-11/summary.md",
        }

        result = run_from_args([
            "--db", str(db_file),
            "--date", "2026-02-11",
        ])

        assert "fund_csv" in result
        mock_score_funds.assert_called_once()
        mock_score_stocks.assert_called_once()

    def test_run_from_args_empty_args_uses_defaults(self, tmp_dir, monkeypatch):
        """Test that empty args list uses default values and fails on missing db."""
        # Use a non-existent path that is guaranteed not to exist
        non_existent = tmp_dir / "nonexistent" / "db.duckdb"
        with pytest.raises(FileNotFoundError):
            run_from_args(["--db", str(non_existent)])
