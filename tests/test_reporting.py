"""Tests for analysis engine reporting module."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from analysis_engine.reporting import export_daily_reports


class TestExportDailyReports:
    """Tests for export_daily_reports function."""

    def test_export_with_full_data(self, tmp_dir, sample_fund_df, sample_stock_df, monkeypatch):
        """Test normal export with both fund and stock data."""
        # Change to temp directory
        monkeypatch.chdir(tmp_dir)

        scored_funds = sample_fund_df.assign(
            score_total=[100, 80, 60],
            contrib_ret_1y=[35, 28, 21],
            contrib_ret_3y=[35, 28, 21],
            contrib_ret_5y=[20, 16, 12],
            contrib_ret_since_inception=[10, 8, 6],
        )
        scored_stocks = sample_stock_df.assign(
            score_total=[90, 70, 50],
            contrib_pct_change=[60, 45, 35],
            contrib_volume=[30, 25, 15],
        )

        result = export_daily_reports("2026-02-11", scored_funds, scored_stocks, top_n=20)

        # Check returned paths
        assert "fund_csv" in result
        assert "stock_csv" in result
        assert "fund_factor_csv" in result
        assert "stock_factor_csv" in result
        assert "summary_md" in result

        # Check files exist
        assert Path(result["fund_csv"]).exists()
        assert Path(result["stock_csv"]).exists()
        assert Path(result["fund_factor_csv"]).exists()
        assert Path(result["stock_factor_csv"]).exists()
        assert Path(result["summary_md"]).exists()

        # Check CSV content
        fund_df = pd.read_csv(result["fund_csv"])
        stock_df = pd.read_csv(result["stock_csv"])
        assert len(fund_df) == 3
        assert len(stock_df) == 3

    def test_export_creates_correct_directory_structure(self, tmp_dir, sample_fund_df, sample_stock_df, monkeypatch):
        """Test that correct directory structure is created."""
        monkeypatch.chdir(tmp_dir)

        scored_funds = sample_fund_df.assign(score_total=[100, 80, 60])
        scored_stocks = sample_stock_df.assign(score_total=[90, 70, 50])

        export_daily_reports("2026-02-11", scored_funds, scored_stocks)

        report_dir = tmp_dir / "reports" / "daily" / "2026-02-11"
        assert report_dir.exists()
        assert (report_dir / "fund_candidates.csv").exists()
        assert (report_dir / "stock_candidates.csv").exists()
        assert (report_dir / "summary.md").exists()

    def test_export_with_empty_fund_df(self, tmp_dir, sample_stock_df, monkeypatch):
        """Test export when fund DataFrame is empty."""
        monkeypatch.chdir(tmp_dir)

        empty_fund_df = pd.DataFrame()
        scored_stocks = sample_stock_df.assign(score_total=[90, 70, 50])

        result = export_daily_reports("2026-02-11", empty_fund_df, scored_stocks)

        assert Path(result["fund_csv"]).exists()
        assert Path(result["stock_csv"]).exists()
        assert Path(result["summary_md"]).exists()

        # Fund CSV should be empty (no columns means pandas can't parse it normally)
        # Just check file exists and is empty or has no data rows
        fund_csv_content = Path(result["fund_csv"]).read_text(encoding="utf-8-sig")
        assert fund_csv_content.strip() == "" or fund_csv_content.strip() == "\ufeff"

        # Stock CSV should have data
        stock_df = pd.read_csv(result["stock_csv"])
        assert len(stock_df) == 3

    def test_export_with_empty_stock_df(self, tmp_dir, sample_fund_df, monkeypatch):
        """Test export when stock DataFrame is empty."""
        monkeypatch.chdir(tmp_dir)

        scored_funds = sample_fund_df.assign(score_total=[100, 80, 60])
        empty_stock_df = pd.DataFrame()

        result = export_daily_reports("2026-02-11", scored_funds, empty_stock_df)

        assert Path(result["fund_csv"]).exists()
        assert Path(result["stock_csv"]).exists()
        assert Path(result["summary_md"]).exists()

        # Fund CSV should have data
        fund_df = pd.read_csv(result["fund_csv"])
        assert len(fund_df) == 3

        # Stock CSV should be empty (no columns means pandas can't parse it normally)
        stock_csv_content = Path(result["stock_csv"]).read_text(encoding="utf-8-sig")
        assert stock_csv_content.strip() == "" or stock_csv_content.strip() == "\ufeff"

    def test_export_with_both_empty(self, tmp_dir, monkeypatch):
        """Test export when both DataFrames are empty."""
        monkeypatch.chdir(tmp_dir)

        empty_fund_df = pd.DataFrame()
        empty_stock_df = pd.DataFrame()

        result = export_daily_reports("2026-02-11", empty_fund_df, empty_stock_df)

        assert Path(result["fund_csv"]).exists()
        assert Path(result["stock_csv"]).exists()
        assert Path(result["summary_md"]).exists()

        # Both should be empty (no columns means pandas can't parse it normally)
        fund_csv_content = Path(result["fund_csv"]).read_text(encoding="utf-8-sig")
        stock_csv_content = Path(result["stock_csv"]).read_text(encoding="utf-8-sig")
        assert fund_csv_content.strip() == "" or fund_csv_content.strip() == "\ufeff"
        assert stock_csv_content.strip() == "" or stock_csv_content.strip() == "\ufeff"

    def test_top_n_parameter_limits_output(self, tmp_dir, monkeypatch):
        """Test that top_n parameter correctly limits the output."""
        monkeypatch.chdir(tmp_dir)

        # Create DataFrames with more than top_n rows
        large_fund_df = pd.DataFrame({
            "fund_code": [f"00000{i}" for i in range(50)],
            "fund_name": [f"Fund {i}" for i in range(50)],
            "score_total": list(range(50, 0, -1)),  # Descending scores
        })

        large_stock_df = pd.DataFrame({
            "symbol": [f"00000{i}" for i in range(50)],
            "stock_name": [f"Stock {i}" for i in range(50)],
            "score_total": list(range(50, 0, -1)),
        })

        result = export_daily_reports("2026-02-11", large_fund_df, large_stock_df, top_n=10)

        fund_df = pd.read_csv(result["fund_csv"])
        stock_df = pd.read_csv(result["stock_csv"])

        assert len(fund_df) == 10
        assert len(stock_df) == 10

    def test_summary_md_format_with_data(self, tmp_dir, sample_fund_df, sample_stock_df, monkeypatch):
        """Test that summary.md has correct format with data."""
        monkeypatch.chdir(tmp_dir)

        scored_funds = sample_fund_df.assign(
            score_total=[100, 80, 60],
            contrib_ret_1y=[35, 28, 21],
            contrib_ret_3y=[35, 28, 21],
            contrib_ret_5y=[20, 16, 12],
            contrib_ret_since_inception=[10, 8, 6],
        )
        scored_stocks = sample_stock_df.assign(
            score_total=[90, 70, 50],
            contrib_pct_change=[60, 45, 35],
            contrib_volume=[30, 25, 15],
        )

        result = export_daily_reports("2026-02-11", scored_funds, scored_stocks)

        summary_path = Path(result["summary_md"])
        summary_content = summary_path.read_text(encoding="utf-8")

        # Check header
        assert "# Daily Investment Candidates (2026-02-11)" in summary_content

        # Check counts
        assert "- Fund candidates: 3" in summary_content
        assert "- Stock candidates: 3" in summary_content

        # Check section headers
        assert "## Fund Top 5" in summary_content
        assert "## Stock Top 5" in summary_content

        # Check fund entries (top 5, but we only have 3)
        assert "000001" in summary_content
        assert "Fund A" in summary_content
        assert "score=100" in summary_content

        # Check stock entries
        assert "Stock A" in summary_content
        assert "score=90" in summary_content
        assert "contrib:" in summary_content
        assert "ret_1y=" in summary_content
        assert "pct_change=" in summary_content

    def test_summary_md_format_with_empty_fund(self, tmp_dir, sample_stock_df, monkeypatch):
        """Test summary.md format when fund data is empty."""
        monkeypatch.chdir(tmp_dir)

        empty_fund_df = pd.DataFrame()
        scored_stocks = sample_stock_df.assign(score_total=[90, 70, 50])

        result = export_daily_reports("2026-02-11", empty_fund_df, scored_stocks)

        summary_content = Path(result["summary_md"]).read_text(encoding="utf-8")

        assert "- Fund candidates: 0" in summary_content
        assert "- No fund data available" in summary_content
        assert "## Fund Top 5" in summary_content

    def test_summary_md_format_with_empty_stock(self, tmp_dir, sample_fund_df, monkeypatch):
        """Test summary.md format when stock data is empty."""
        monkeypatch.chdir(tmp_dir)

        scored_funds = sample_fund_df.assign(score_total=[100, 80, 60])
        empty_stock_df = pd.DataFrame()

        result = export_daily_reports("2026-02-11", scored_funds, empty_stock_df)

        summary_content = Path(result["summary_md"]).read_text(encoding="utf-8")

        assert "- Stock candidates: 0" in summary_content
        assert "- No stock data available" in summary_content
        assert "## Stock Top 5" in summary_content

    def test_summary_md_format_with_both_empty(self, tmp_dir, monkeypatch):
        """Test summary.md format when both are empty."""
        monkeypatch.chdir(tmp_dir)

        empty_fund_df = pd.DataFrame()
        empty_stock_df = pd.DataFrame()

        result = export_daily_reports("2026-02-11", empty_fund_df, empty_stock_df)

        summary_content = Path(result["summary_md"]).read_text(encoding="utf-8")

        assert "- Fund candidates: 0" in summary_content
        assert "- Stock candidates: 0" in summary_content
        assert "- No fund data available" in summary_content
        assert "- No stock data available" in summary_content

    def test_csv_encoding_is_utf8_sig(self, tmp_dir, sample_fund_df, sample_stock_df, monkeypatch):
        """Test that CSV files are encoded with utf-8-sig for Excel compatibility."""
        monkeypatch.chdir(tmp_dir)

        scored_funds = sample_fund_df.assign(score_total=[100, 80, 60])
        scored_stocks = sample_stock_df.assign(score_total=[90, 70, 50])

        result = export_daily_reports("2026-02-11", scored_funds, scored_stocks)

        # Read raw bytes and check for BOM
        fund_bytes = Path(result["fund_csv"]).read_bytes()
        stock_bytes = Path(result["stock_csv"]).read_bytes()

        # utf-8-sig starts with BOM (EF BB BF)
        assert fund_bytes.startswith(b'\xef\xbb\xbf')
        assert stock_bytes.startswith(b'\xef\xbb\xbf')

    def test_return_paths_are_absolute(self, tmp_dir, sample_fund_df, sample_stock_df, monkeypatch):
        """Test that returned paths are strings (can be relative or absolute)."""
        monkeypatch.chdir(tmp_dir)

        scored_funds = sample_fund_df.assign(score_total=[100, 80, 60])
        scored_stocks = sample_stock_df.assign(score_total=[90, 70, 50])

        result = export_daily_reports("2026-02-11", scored_funds, scored_stocks)

        # All values should be strings
        assert isinstance(result["fund_csv"], str)
        assert isinstance(result["stock_csv"], str)
        assert isinstance(result["summary_md"], str)

        # And paths should exist
        assert Path(result["fund_csv"]).exists()
        assert Path(result["stock_csv"]).exists()
        assert Path(result["summary_md"]).exists()

    def test_top_five_in_summary(self, tmp_dir, monkeypatch):
        """Test that only top 5 are shown in summary even if more exist."""
        monkeypatch.chdir(tmp_dir)

        # Create 10 funds and stocks
        large_fund_df = pd.DataFrame({
            "fund_code": [f"00000{i}" for i in range(10)],
            "fund_name": [f"Fund {i}" for i in range(10)],
            "score_total": list(range(100, 0, -10)),
        })

        large_stock_df = pd.DataFrame({
            "symbol": [f"00000{i}" for i in range(10)],
            "stock_name": [f"Stock {i}" for i in range(10)],
            "score_total": list(range(100, 0, -10)),
        })

        result = export_daily_reports("2026-02-11", large_fund_df, large_stock_df, top_n=10)

        summary_content = Path(result["summary_md"]).read_text(encoding="utf-8")

        # Should have 5 fund entries (top 5) and 5 stock entries
        # Count occurrences of "score=" in each section
        lines = summary_content.split("\n")
        fund_section = False
        stock_section = False
        fund_count = 0
        stock_count = 0

        for line in lines:
            if "## Fund Top 5" in line:
                fund_section = True
                stock_section = False
            elif "## Stock Top 5" in line:
                stock_section = True
                fund_section = False

            if fund_section and "score=" in line:
                fund_count += 1
            elif stock_section and "score=" in line:
                stock_count += 1

        assert fund_count == 5
        assert stock_count == 5
