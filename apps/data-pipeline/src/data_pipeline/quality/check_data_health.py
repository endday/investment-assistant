from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from data_pipeline.quality import QualityStatus


@dataclass(slots=True)
class QualityThresholds:
    coverage_warn: float = 0.95
    coverage_fail: float = 0.80
    missing_warn: float = 0.20
    missing_fail: float = 0.50
    anomaly_warn: float = 0.05
    anomaly_fail: float = 0.20


def _safe_ratio(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 4)


def _missing_rates(frame: pd.DataFrame, required_cols: list[str]) -> dict[str, float]:
    rates: dict[str, float] = {}
    if frame.empty:
        for col in required_cols:
            rates[col] = 1.0
        return rates

    for col in required_cols:
        if col not in frame.columns:
            rates[col] = 1.0
        else:
            rates[col] = round(float(frame[col].isna().mean()), 4)
    return rates


def _fund_anomaly_rate(frame: pd.DataFrame) -> float:
    if frame.empty:
        return 1.0
    checks = []
    if "ret_1y" in frame.columns:
        checks.append(pd.to_numeric(frame["ret_1y"], errors="coerce").abs() > 300)
    if "ret_3y" in frame.columns:
        checks.append(pd.to_numeric(frame["ret_3y"], errors="coerce").abs() > 1000)
    if "ret_5y" in frame.columns:
        checks.append(pd.to_numeric(frame["ret_5y"], errors="coerce").abs() > 2000)
    if "scale_billion" in frame.columns:
        checks.append(pd.to_numeric(frame["scale_billion"], errors="coerce") < 0)

    if not checks:
        return 0.0

    mask = checks[0]
    for extra in checks[1:]:
        mask = mask | extra
    return round(float(mask.fillna(False).mean()), 4)


def _stock_anomaly_rate(frame: pd.DataFrame) -> float:
    if frame.empty:
        return 1.0

    checks = []
    if "close_price" in frame.columns:
        checks.append(pd.to_numeric(frame["close_price"], errors="coerce") <= 0)
    if "pct_change" in frame.columns:
        checks.append(pd.to_numeric(frame["pct_change"], errors="coerce").abs() > 30)
    if "volume" in frame.columns:
        checks.append(pd.to_numeric(frame["volume"], errors="coerce") < 0)

    if not checks:
        return 0.0

    mask = checks[0]
    for extra in checks[1:]:
        mask = mask | extra
    return round(float(mask.fillna(False).mean()), 4)


def _severity(coverage: float, max_missing: float, anomaly: float, t: QualityThresholds) -> QualityStatus:
    if coverage < t.coverage_fail or max_missing > t.missing_fail or anomaly > t.anomaly_fail:
        return QualityStatus.FAILED
    if coverage < t.coverage_warn or max_missing > t.missing_warn or anomaly > t.anomaly_warn:
        return QualityStatus.DEGRADED
    return QualityStatus.OK


def check_data_health(
    fund_df: pd.DataFrame,
    stock_df: pd.DataFrame,
    unresolved_fund_failures: int,
    unresolved_stock_failures: int,
    thresholds: QualityThresholds | None = None,
) -> dict:
    t = thresholds or QualityThresholds()

    fund_total = len(fund_df) + unresolved_fund_failures
    stock_total = len(stock_df) + unresolved_stock_failures

    fund_coverage = _safe_ratio(len(fund_df), fund_total)
    stock_coverage = _safe_ratio(len(stock_df), stock_total)

    fund_missing = _missing_rates(fund_df, ["ret_1y", "ret_3y", "scale_billion"])
    stock_missing = _missing_rates(stock_df, ["close_price", "pct_change", "volume"])

    fund_max_missing = max(fund_missing.values()) if fund_missing else 0.0
    stock_max_missing = max(stock_missing.values()) if stock_missing else 0.0

    fund_anomaly = _fund_anomaly_rate(fund_df)
    stock_anomaly = _stock_anomaly_rate(stock_df)

    fund_status = _severity(fund_coverage, fund_max_missing, fund_anomaly, t)
    stock_status = _severity(stock_coverage, stock_max_missing, stock_anomaly, t)

    final_status = QualityStatus.OK
    if QualityStatus.FAILED in (fund_status, stock_status):
        final_status = QualityStatus.FAILED
    elif QualityStatus.DEGRADED in (fund_status, stock_status):
        final_status = QualityStatus.DEGRADED

    return {
        "status": final_status,
        "thresholds": {
            "coverage_warn": t.coverage_warn,
            "coverage_fail": t.coverage_fail,
            "missing_warn": t.missing_warn,
            "missing_fail": t.missing_fail,
            "anomaly_warn": t.anomaly_warn,
            "anomaly_fail": t.anomaly_fail,
        },
        "fund": {
            "status": fund_status,
            "success": len(fund_df),
            "total": fund_total,
            "coverage": fund_coverage,
            "missing_rate": fund_missing,
            "anomaly_rate": fund_anomaly,
            "unresolved_failures": unresolved_fund_failures,
        },
        "stock": {
            "status": stock_status,
            "success": len(stock_df),
            "total": stock_total,
            "coverage": stock_coverage,
            "missing_rate": stock_missing,
            "anomaly_rate": stock_anomaly,
            "unresolved_failures": unresolved_stock_failures,
        },
    }
