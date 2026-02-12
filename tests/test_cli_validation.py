"""Tests for CLI argument validation."""

from __future__ import annotations

import contextlib
import io

import pytest

from data_pipeline.cli import run_from_args, run_quality_from_args, run_retry_from_args


def _assert_cli_error(fn, argv: list[str]) -> None:
    """Helper to assert that a CLI call exits with error."""
    with contextlib.redirect_stderr(io.StringIO()):
        with pytest.raises(SystemExit):
            fn(argv)


def test_fetch_rejects_invalid_date_format() -> None:
    """Test that invalid date format is rejected."""
    _assert_cli_error(run_from_args, ["--date", "2026/02/11"])


def test_fetch_rejects_non_positive_request_interval() -> None:
    """Test that non-positive request interval is rejected."""
    _assert_cli_error(run_from_args, ["--request-interval", "0"])


def test_fetch_rejects_non_positive_workers() -> None:
    """Test that non-positive workers is rejected."""
    _assert_cli_error(run_from_args, ["--workers", "0"])


def test_retry_rejects_non_positive_max_items() -> None:
    """Test that non-positive max items is rejected."""
    _assert_cli_error(run_retry_from_args, ["--max-items", "0"])


def test_retry_rejects_invalid_error_types() -> None:
    """Test that unknown retry error types are rejected."""
    _assert_cli_error(run_retry_from_args, ["--retry-error-types", "FOO,BAR"])


def test_quality_rejects_out_of_range_threshold() -> None:
    """Test that out-of-range threshold is rejected."""
    _assert_cli_error(run_quality_from_args, ["--coverage-warn", "1.2"])


def test_quality_rejects_invalid_warn_fail_relation() -> None:
    """Test that warn threshold must be less than fail threshold."""
    _assert_cli_error(
        run_quality_from_args,
        ["--missing-warn", "0.7", "--missing-fail", "0.5"],
    )
