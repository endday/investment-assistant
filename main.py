#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Fund AI Picker unified CLI entrypoint."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from time import perf_counter


ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "apps"))
sys.path.insert(0, str(ROOT / "apps" / "data-pipeline" / "src"))
sys.path.insert(0, str(ROOT / "apps" / "analysis-engine" / "src"))

from analysis_engine.cli import run_from_args as run_analysis  # noqa: E402
from data_pipeline.cli import run_from_args as run_fetch  # noqa: E402
from data_pipeline.cli import run_quality_from_args as run_quality  # noqa: E402
from data_pipeline.cli import run_retry_from_args as run_retry  # noqa: E402
from shared.logging_config import configure_logging, get_logger  # noqa: E402

# Initialize structured logging
configure_logging(json_output=True, log_level="INFO")
log = get_logger(__name__)


def _append_jsonl(log_file: Path, payload: dict) -> None:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _build_event(
    event: str,
    run_date: str | None = None,
    stage: str | None = None,
    status: str | None = None,
    duration_ms: int | None = None,
    error_message: str | None = None,
    payload: dict | list | str | int | float | None = None,
) -> dict:
    out: dict = {"ts": datetime.now().isoformat(), "event": event}
    if run_date is not None:
        out["run_date"] = run_date
    if stage is not None:
        out["stage"] = stage
    if status is not None:
        out["status"] = status
    if duration_ms is not None:
        out["duration_ms"] = duration_ms
    if error_message is not None:
        out["error_message"] = error_message
    if payload is not None:
        out["payload"] = payload
    return out


def _emit_event(event_payload: dict, log_file: Path | None = None) -> None:
    if log_file is not None:
        _append_jsonl(log_file, event_payload)
    # Use structlog for structured output
    event_name = event_payload.get("event", "unknown")
    status = event_payload.get("status")
    level = "info" if status == "ok" else "error" if status == "failed" else "info"
    log_method = getattr(log, level, log.info)
    # Extract key fields for structured logging
    log_kwargs = {k: v for k, v in event_payload.items() if k != "event"}
    log_method(event_name, **log_kwargs)


def _run_stage(
    stage: str,
    run_date: str,
    action,
    log_file: Path | None = None,
):
    started = perf_counter()
    try:
        result = action()
    except Exception as exc:  # noqa: BLE001
        duration_ms = int((perf_counter() - started) * 1000)
        _emit_event(
            _build_event(
                event=f"{stage}_done",
                run_date=run_date,
                stage=stage,
                status="failed",
                duration_ms=duration_ms,
                error_message=str(exc),
            ),
            log_file=log_file,
        )
        raise
    duration_ms = int((perf_counter() - started) * 1000)
    _emit_event(
        _build_event(
            event=f"{stage}_done",
            run_date=run_date,
            stage=stage,
            status="ok",
            duration_ms=duration_ms,
            payload=result,
        ),
        log_file=log_file,
    )
    return result


def _append_optional_flag(out: list[str], flag: str, value: object) -> None:
    if value is None:
        return
    out += [flag, str(value)]


def _build_pipeline_common_args(args: argparse.Namespace) -> list[str]:
    out = ["--config", args.config]
    _append_optional_flag(out, "--date", args.date)
    out += ["--fund-type", args.fund_type, "--min-scale", str(args.min_scale)]
    if getattr(args, "enrich_details", False):
        out += ["--enrich-details"]
    _append_optional_flag(out, "--ret-1y-min", args.ret_1y_min)
    _append_optional_flag(out, "--ret-3y-min", args.ret_3y_min)
    _append_optional_flag(out, "--ret-5y-min", args.ret_5y_min)
    out += ["--workers", str(getattr(args, "workers", 4))]
    out += ["--request-interval", str(args.request_interval), "--request-jitter", str(args.request_jitter)]
    _append_optional_flag(out, "--limit", args.limit)
    return out


def _add_pipeline_common_options(parser: argparse.ArgumentParser, include_max_items: bool = False) -> None:
    parser.add_argument("--config", type=str, default="conf/pipeline.yaml", help="YAML config path")
    parser.add_argument("--date", type=str, help="Run date YYYY-MM-DD")
    parser.add_argument("--fund-type", type=str, default="全部", help="Fund type")
    parser.add_argument("--min-scale", type=float, default=1.0, help="Minimum fund scale in billion")
    parser.add_argument("--enrich-details", action="store_true", help="Fetch per-fund detailed fields (slower)")
    parser.add_argument("--ret-1y-min", type=float, default=None, help="Pre-filter: 1Y return minimum")
    parser.add_argument("--ret-3y-min", type=float, default=None, help="Pre-filter: 3Y return minimum")
    parser.add_argument("--ret-5y-min", type=float, default=None, help="Pre-filter: 5Y return minimum")
    parser.add_argument("--limit", type=int, default=None, help="Optional limit for quick runs")
    parser.add_argument("--workers", type=int, default=4, help="Concurrent workers for per-fund fetch")
    parser.add_argument("--request-interval", type=float, default=0.8, help="Base sleep seconds between requests")
    parser.add_argument("--request-jitter", type=float, default=0.3, help="Random jitter seconds around sleep")
    if include_max_items:
        parser.add_argument("--max-items", type=int, default=200, help="Max pending failures to retry")


def _add_quality_threshold_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--coverage-warn", type=float, default=0.95, help="Coverage warning threshold")
    parser.add_argument("--coverage-fail", type=float, default=0.80, help="Coverage fail threshold")
    parser.add_argument("--missing-warn", type=float, default=0.20, help="Missing warning threshold")
    parser.add_argument("--missing-fail", type=float, default=0.50, help="Missing fail threshold")
    parser.add_argument("--anomaly-warn", type=float, default=0.05, help="Anomaly warning threshold")
    parser.add_argument("--anomaly-fail", type=float, default=0.20, help="Anomaly fail threshold")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fund AI Picker monorepo CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    fetch = subparsers.add_parser("fetch", help="Run data ingestion")
    _add_pipeline_common_options(fetch)

    analyze = subparsers.add_parser("analyze", help="Run fund+stock scoring")
    analyze.add_argument("--date", type=str, help="Run date YYYY-MM-DD")
    analyze.add_argument("--db", type=str, default="data/warehouse/fund_picker.duckdb", help="DuckDB path")
    analyze.add_argument("--top", type=int, default=20, help="Top N outputs")
    analyze.add_argument("--profile", type=str, default="default", help="Scoring profile")

    run_daily = subparsers.add_parser("run-daily", help="Run fetch then analyze")
    _add_pipeline_common_options(run_daily, include_max_items=True)
    _add_quality_threshold_options(run_daily)
    run_daily.add_argument("--top", type=int, default=20, help="Top N outputs")
    run_daily.add_argument("--profile", type=str, default="default", help="Scoring profile")

    retry = subparsers.add_parser("retry", help="Retry unresolved fetch failures")
    _add_pipeline_common_options(retry, include_max_items=True)
    retry.add_argument(
        "--retry-error-types",
        type=str,
        default=None,
        help="Comma-separated retry error types, e.g. TIMEOUT,NETWORK_ERROR",
    )

    quality = subparsers.add_parser("quality", help="Run quality checks for a run date")
    _add_pipeline_common_options(quality)
    _add_quality_threshold_options(quality)

    return parser


def _to_pipeline_args(args: argparse.Namespace) -> list[str]:
    return _build_pipeline_common_args(args)


def _to_analysis_args(args: argparse.Namespace) -> list[str]:
    out = []
    if args.date:
        out += ["--date", args.date]
    out += ["--db", args.db if hasattr(args, "db") else "data/warehouse/fund_picker.duckdb"]
    out += ["--top", str(args.top)]
    if hasattr(args, "profile"):
        out += ["--profile", args.profile]
    return out


def _to_retry_args(args: argparse.Namespace) -> list[str]:
    out = _build_pipeline_common_args(args)
    out += ["--max-items", str(args.max_items)]
    if getattr(args, "retry_error_types", None):
        out += ["--retry-error-types", str(args.retry_error_types)]
    return out


def _to_quality_args(args: argparse.Namespace) -> list[str]:
    out = _build_pipeline_common_args(args)
    out += [
        "--coverage-warn",
        str(args.coverage_warn),
        "--coverage-fail",
        str(args.coverage_fail),
        "--missing-warn",
        str(args.missing_warn),
        "--missing-fail",
        str(args.missing_fail),
        "--anomaly-warn",
        str(args.anomaly_warn),
        "--anomaly-fail",
        str(args.anomaly_fail),
    ]
    return out


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "fetch":
        run_date = args.date or datetime.today().strftime("%Y-%m-%d")
        _run_stage("fetch", run_date, lambda: run_fetch(_to_pipeline_args(args)))
        return

    if args.command == "analyze":
        run_date = args.date or datetime.today().strftime("%Y-%m-%d")
        _run_stage("analyze", run_date, lambda: run_analysis(_to_analysis_args(args)))
        return

    if args.command == "retry":
        run_date = args.date or datetime.today().strftime("%Y-%m-%d")
        _run_stage("retry", run_date, lambda: run_retry(_to_retry_args(args)))
        return

    if args.command == "quality":
        run_date = args.date or datetime.today().strftime("%Y-%m-%d")
        _run_stage("quality", run_date, lambda: run_quality(_to_quality_args(args)))
        return

    if args.command == "run-daily":
        run_date = args.date or datetime.today().strftime("%Y-%m-%d")
        run_meta = {"run_date": run_date, "started_at": datetime.now().isoformat()}
        log_file = Path("logs") / run_date / "run.jsonl"
        _emit_event(
            _build_event(
                event="run_daily_start",
                run_date=run_date,
                stage="orchestration",
                status="started",
            ),
            log_file=log_file,
        )

        try:
            fetch_report = _run_stage(
                "fetch",
                run_date,
                lambda: run_fetch(_to_pipeline_args(args)),
                log_file=log_file,
            )
            run_meta["fetch"] = fetch_report

            retry_report = _run_stage(
                "retry",
                run_date,
                lambda: run_retry(_to_retry_args(args)),
                log_file=log_file,
            )
            run_meta["retry"] = retry_report

            quality_report = _run_stage(
                "quality",
                run_date,
                lambda: run_quality(_to_quality_args(args)),
                log_file=log_file,
            )
            run_meta["quality"] = quality_report

            analysis_args = []
            if args.date:
                analysis_args += ["--date", args.date]
            analysis_args += ["--db", "data/warehouse/fund_picker.duckdb", "--top", str(args.top)]
            if hasattr(args, "profile"):
                analysis_args += ["--profile", args.profile]
            outputs = _run_stage(
                "analyze",
                run_date,
                lambda: run_analysis(analysis_args),
                log_file=log_file,
            )
            run_meta["analyze"] = outputs

            run_meta["finished_at"] = datetime.now().isoformat()
            run_meta["status"] = quality_report.get("status", "unknown")
            report_dir = Path("reports") / "daily" / run_date
            report_dir.mkdir(parents=True, exist_ok=True)
            (report_dir / "run_metadata.json").write_text(
                json.dumps(run_meta, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            _emit_event(
                _build_event(
                    event="run_daily_finish",
                    run_date=run_date,
                    stage="orchestration",
                    status=run_meta["status"],
                ),
                log_file=log_file,
            )
        except Exception as exc:  # noqa: BLE001
            run_meta["finished_at"] = datetime.now().isoformat()
            run_meta["status"] = "failed"
            report_dir = Path("reports") / "daily" / run_date
            report_dir.mkdir(parents=True, exist_ok=True)
            (report_dir / "run_metadata.json").write_text(
                json.dumps(run_meta, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            _emit_event(
                _build_event(
                    event="run_daily_finish",
                    run_date=run_date,
                    stage="orchestration",
                    status="failed",
                    error_message=str(exc),
                ),
                log_file=log_file,
            )
            raise
        return


if __name__ == "__main__":
    main()
