from __future__ import annotations

from datetime import datetime
from typing import cast

from prefect import flow, task

from analysis_engine.cli import run_from_args as run_analysis
from data_pipeline.cli import run_from_args, run_quality_from_args, run_retry_from_args


@task
def fetch_task(run_date: str, fund_type: str, min_scale: float, limit: int | None) -> dict:
    args = ["--date", run_date, "--fund-type", fund_type, "--min-scale", str(min_scale)]
    if limit is not None:
        args += ["--limit", str(limit)]
    return run_from_args(args)


@task
def retry_task(
    run_date: str,
    fund_type: str,
    min_scale: float,
    limit: int | None,
    max_items: int,
    retry_error_types: str | None = None,
) -> dict:
    args = [
        "--date",
        run_date,
        "--fund-type",
        fund_type,
        "--min-scale",
        str(min_scale),
        "--max-items",
        str(max_items),
    ]
    if retry_error_types:
        args += ["--retry-error-types", retry_error_types]
    if limit is not None:
        args += ["--limit", str(limit)]
    return run_retry_from_args(args)


@task
def quality_task(run_date: str, fund_type: str, min_scale: float, limit: int | None) -> dict:
    args = ["--date", run_date, "--fund-type", fund_type, "--min-scale", str(min_scale)]
    if limit is not None:
        args += ["--limit", str(limit)]
    return run_quality_from_args(args)


@task
def analyze_task(run_date: str, db_path: str = "data/warehouse/fund_picker.duckdb", top: int = 20, profile: str = "default") -> dict:
    args = ["--date", run_date, "--db", db_path, "--top", str(top), "--profile", profile]
    return cast(dict, run_analysis(args))


@flow(name="fund-ai-picker-daily")
def daily_orchestration_flow(
    run_date: str | None = None,
    fund_type: str = "全部",
    min_scale: float = 1.0,
    limit: int | None = None,
    max_retry_items: int = 200,
    retry_error_types: str | None = None,
    top: int = 20,
    profile: str = "default",
    db_path: str = "data/warehouse/fund_picker.duckdb",
) -> dict:
    target_date = run_date or datetime.today().strftime("%Y-%m-%d")
    fetch_report = fetch_task(target_date, fund_type, min_scale, limit)
    retry_report = retry_task(target_date, fund_type, min_scale, limit, max_retry_items, retry_error_types)
    quality_report = quality_task(target_date, fund_type, min_scale, limit)
    analyze_report = analyze_task(target_date, db_path, top, profile)
    return {
        "run_date": target_date,
        "fetch": fetch_report,
        "retry": retry_report,
        "quality": quality_report,
        "analyze": analyze_report,
    }


if __name__ == "__main__":
    print(daily_orchestration_flow())
