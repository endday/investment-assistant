from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

import yaml

from data_pipeline.config import DEFAULT_FUND_COMPARE_COLUMN_MAP, PipelineConfig
from data_pipeline.flows.daily_flow import run_daily_pipeline
from data_pipeline.flows.quality_flow import run_quality_gate
from data_pipeline.flows.retry_flow import run_retry_failures
from data_pipeline.quality.check_data_health import QualityThresholds
from data_pipeline.storage.warehouse import ErrorType


def _provided_flags(argv: list[str] | None) -> set[str]:
    if not argv:
        return set()
    out: set[str] = set()
    for token in argv:
        if token.startswith("--"):
            out.add(token.split("=")[0])
    return out


def _load_config(path_str: str) -> dict:
    if not path_str:
        return {}
    path = Path(path_str)
    if not path.exists():
        return {}
    try:
        content = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return content if isinstance(content, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _apply_config_defaults(args: argparse.Namespace, config: dict, provided: set[str], keys: list[str]) -> argparse.Namespace:
    for key in keys:
        flag = f"--{key.replace('_', '-')}"
        if flag in provided:
            continue
        if key in config and hasattr(args, key):
            setattr(args, key, config[key])
    return args


def _validate_common_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.min_scale < 0:
        parser.error("--min-scale must be >= 0")
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be > 0")
    if args.request_interval <= 0:
        parser.error("--request-interval must be > 0")
    if args.request_jitter < 0:
        parser.error("--request-jitter must be >= 0")
    if args.workers <= 0:
        parser.error("--workers must be > 0")
    for key in ("ret_1y_min", "ret_3y_min", "ret_5y_min"):
        value = getattr(args, key)
        if value is not None and not isinstance(value, (int, float)):
            parser.error(f"--{key.replace('_', '-')} must be a number")


def _validate_retry_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.max_items <= 0:
        parser.error("--max-items must be > 0")


def _validate_quality_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    metric_keys = [
        "coverage_warn",
        "coverage_fail",
        "missing_warn",
        "missing_fail",
        "anomaly_warn",
        "anomaly_fail",
    ]
    for key in metric_keys:
        value = getattr(args, key)
        if not 0 <= value <= 1:
            parser.error(f"--{key.replace('_', '-')} must be between 0 and 1")

    if args.coverage_warn < args.coverage_fail:
        parser.error("--coverage-warn must be >= --coverage-fail")
    if args.missing_warn > args.missing_fail:
        parser.error("--missing-warn must be <= --missing-fail")
    if args.anomaly_warn > args.anomaly_fail:
        parser.error("--anomaly-warn must be <= --anomaly-fail")


def _parse_run_date(parser: argparse.ArgumentParser, raw_date: str):
    try:
        return datetime.strptime(raw_date, "%Y-%m-%d").date()
    except ValueError:
        parser.error("--date must be in YYYY-MM-DD format")


def _resolve_fund_compare_column_map(config: dict) -> dict[str, str]:
    raw_map = config.get("fund_compare_column_map")
    if not isinstance(raw_map, dict):
        return dict(DEFAULT_FUND_COMPARE_COLUMN_MAP)
    resolved: dict[str, str] = {}
    for key, value in raw_map.items():
        if isinstance(key, str) and isinstance(value, str):
            resolved[key] = value
    return resolved or dict(DEFAULT_FUND_COMPARE_COLUMN_MAP)


def _parse_error_types(raw_value: str | list[str] | None) -> list[ErrorType] | None:
    if raw_value is None:
        return None
    if isinstance(raw_value, list):
        candidates = [str(item).strip() for item in raw_value]
    else:
        candidates = [token.strip() for token in str(raw_value).split(",")]
    mapping = {item.value: item for item in ErrorType}
    resolved: list[ErrorType] = []
    invalid: list[str] = []
    for token in candidates:
        if not token:
            continue
        key = token.upper()
        if key in mapping:
            resolved.append(mapping[key])
        else:
            invalid.append(token)
    if invalid:
        valid_values = ", ".join(item.value for item in ErrorType)
        raise ValueError(f"invalid --retry-error-types values: {invalid}. valid values: {valid_values}")
    return resolved or None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Data pipeline commands")
    parser.add_argument("--config", type=str, default="conf/pipeline.yaml", help="YAML config path")
    parser.add_argument("--date", type=str, default=datetime.today().strftime("%Y-%m-%d"), help="Run date")
    parser.add_argument("--fund-type", type=str, default="全部", help="Fund type")
    parser.add_argument("--min-scale", type=float, default=1.0, help="Min fund scale (billion)")
    parser.add_argument("--enrich-details", action="store_true", help="Fetch per-fund detailed fields (slower)")
    parser.add_argument("--ret-1y-min", type=float, default=None, help="Pre-filter: 1Y return minimum")
    parser.add_argument("--ret-3y-min", type=float, default=None, help="Pre-filter: 3Y return minimum")
    parser.add_argument("--ret-5y-min", type=float, default=None, help="Pre-filter: 5Y return minimum")
    parser.add_argument("--limit", type=int, default=None, help="Optional limit for fast run")
    parser.add_argument("--workers", type=int, default=4, help="Concurrent workers for per-fund fetch")
    parser.add_argument("--request-interval", type=float, default=0.8, help="Base sleep seconds between requests")
    parser.add_argument("--request-jitter", type=float, default=0.3, help="Random jitter seconds around base sleep")
    return parser


def run_from_args(argv: list[str] | None = None) -> dict:
    parser = build_parser()
    args = parser.parse_args(argv)
    provided = _provided_flags(argv)
    cfg = _load_config(args.config)
    args = _apply_config_defaults(
        args,
        cfg,
        provided,
        [
            "date",
            "fund_type",
            "min_scale",
            "enrich_details",
            "ret_1y_min",
            "ret_3y_min",
            "ret_5y_min",
            "limit",
            "workers",
            "request_interval",
            "request_jitter",
        ],
    )
    _validate_common_args(parser, args)
    run_date = _parse_run_date(parser, args.date)

    config = PipelineConfig(
        run_date=run_date,
        fund_type=args.fund_type,
        min_scale=args.min_scale,
        enrich_details=args.enrich_details,
        ret_1y_min=args.ret_1y_min,
        ret_3y_min=args.ret_3y_min,
        ret_5y_min=args.ret_5y_min,
        limit=args.limit,
        workers=args.workers,
        request_interval=args.request_interval,
        request_jitter=args.request_jitter,
        fund_compare_column_map=_resolve_fund_compare_column_map(cfg),
    )
    return run_daily_pipeline(config)


def build_retry_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Retry unresolved failures")
    parser.add_argument("--config", type=str, default="conf/pipeline.yaml", help="YAML config path")
    parser.add_argument("--date", type=str, default=datetime.today().strftime("%Y-%m-%d"), help="Run date")
    parser.add_argument("--fund-type", type=str, default="全部", help="Fallback fund type")
    parser.add_argument("--min-scale", type=float, default=1.0, help="Min fund scale (billion)")
    parser.add_argument("--enrich-details", action="store_true", help="Fetch per-fund detailed fields (slower)")
    parser.add_argument("--ret-1y-min", type=float, default=None, help="Pre-filter: 1Y return minimum")
    parser.add_argument("--ret-3y-min", type=float, default=None, help="Pre-filter: 3Y return minimum")
    parser.add_argument("--ret-5y-min", type=float, default=None, help="Pre-filter: 5Y return minimum")
    parser.add_argument("--limit", type=int, default=None, help="Optional fetch limit")
    parser.add_argument("--workers", type=int, default=4, help="Concurrent workers for per-fund fetch")
    parser.add_argument("--max-items", type=int, default=200, help="Max pending failures to retry")
    parser.add_argument(
        "--retry-error-types",
        type=str,
        default=None,
        help="Comma-separated error types for selective retry",
    )
    parser.add_argument("--request-interval", type=float, default=0.8, help="Base sleep seconds between requests")
    parser.add_argument("--request-jitter", type=float, default=0.3, help="Random jitter seconds around base sleep")
    return parser


def run_retry_from_args(argv: list[str] | None = None) -> dict:
    parser = build_retry_parser()
    args = parser.parse_args(argv)
    provided = _provided_flags(argv)
    cfg = _load_config(args.config)
    args = _apply_config_defaults(
        args,
        cfg,
        provided,
        [
            "date",
            "fund_type",
            "min_scale",
            "enrich_details",
            "ret_1y_min",
            "ret_3y_min",
            "ret_5y_min",
            "limit",
            "workers",
            "request_interval",
            "request_jitter",
            "max_items",
            "retry_error_types",
        ],
    )
    _validate_common_args(parser, args)
    _validate_retry_args(parser, args)
    run_date = _parse_run_date(parser, args.date)
    config = PipelineConfig(
        run_date=run_date,
        fund_type=args.fund_type,
        min_scale=args.min_scale,
        enrich_details=args.enrich_details,
        ret_1y_min=args.ret_1y_min,
        ret_3y_min=args.ret_3y_min,
        ret_5y_min=args.ret_5y_min,
        limit=args.limit,
        workers=args.workers,
        request_interval=args.request_interval,
        request_jitter=args.request_jitter,
        fund_compare_column_map=_resolve_fund_compare_column_map(cfg),
    )
    try:
        retry_error_types = _parse_error_types(args.retry_error_types)
    except ValueError as exc:
        parser.error(str(exc))
    return run_retry_failures(config, max_items=args.max_items, retry_error_types=retry_error_types)


def build_quality_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Quality checks for daily data")
    parser.add_argument("--config", type=str, default="conf/pipeline.yaml", help="YAML config path")
    parser.add_argument("--date", type=str, default=datetime.today().strftime("%Y-%m-%d"), help="Run date")
    parser.add_argument("--fund-type", type=str, default="全部", help="Fund type for metadata")
    parser.add_argument("--min-scale", type=float, default=1.0, help="Min fund scale (billion)")
    parser.add_argument("--enrich-details", action="store_true", help="Metadata only")
    parser.add_argument("--ret-1y-min", type=float, default=None, help="Pre-filter metadata: 1Y return minimum")
    parser.add_argument("--ret-3y-min", type=float, default=None, help="Pre-filter metadata: 3Y return minimum")
    parser.add_argument("--ret-5y-min", type=float, default=None, help="Pre-filter metadata: 5Y return minimum")
    parser.add_argument("--limit", type=int, default=None, help="Optional fetch limit metadata")
    parser.add_argument("--workers", type=int, default=4, help="Concurrent workers metadata")
    parser.add_argument("--request-interval", type=float, default=0.8, help="Base sleep seconds metadata")
    parser.add_argument("--request-jitter", type=float, default=0.3, help="Random jitter seconds metadata")
    parser.add_argument("--coverage-warn", type=float, default=0.95, help="Coverage warning threshold")
    parser.add_argument("--coverage-fail", type=float, default=0.80, help="Coverage fail threshold")
    parser.add_argument("--missing-warn", type=float, default=0.20, help="Missing rate warning threshold")
    parser.add_argument("--missing-fail", type=float, default=0.50, help="Missing rate fail threshold")
    parser.add_argument("--anomaly-warn", type=float, default=0.05, help="Anomaly rate warning threshold")
    parser.add_argument("--anomaly-fail", type=float, default=0.20, help="Anomaly rate fail threshold")
    return parser


def run_quality_from_args(argv: list[str] | None = None) -> dict:
    parser = build_quality_parser()
    args = parser.parse_args(argv)
    provided = _provided_flags(argv)
    cfg = _load_config(args.config)
    args = _apply_config_defaults(
        args,
        cfg,
        provided,
        [
            "date",
            "fund_type",
            "min_scale",
            "enrich_details",
            "ret_1y_min",
            "ret_3y_min",
            "ret_5y_min",
            "limit",
            "workers",
            "request_interval",
            "request_jitter",
            "coverage_warn",
            "coverage_fail",
            "missing_warn",
            "missing_fail",
            "anomaly_warn",
            "anomaly_fail",
        ],
    )
    _validate_common_args(parser, args)
    _validate_quality_args(parser, args)
    run_date = _parse_run_date(parser, args.date)
    config = PipelineConfig(
        run_date=run_date,
        fund_type=args.fund_type,
        min_scale=args.min_scale,
        enrich_details=args.enrich_details,
        ret_1y_min=args.ret_1y_min,
        ret_3y_min=args.ret_3y_min,
        ret_5y_min=args.ret_5y_min,
        limit=args.limit,
        workers=args.workers,
        request_interval=args.request_interval,
        request_jitter=args.request_jitter,
        fund_compare_column_map=_resolve_fund_compare_column_map(cfg),
    )
    thresholds = QualityThresholds(
        coverage_warn=args.coverage_warn,
        coverage_fail=args.coverage_fail,
        missing_warn=args.missing_warn,
        missing_fail=args.missing_fail,
        anomaly_warn=args.anomaly_warn,
        anomaly_fail=args.anomaly_fail,
    )
    return run_quality_gate(config, thresholds=thresholds)
