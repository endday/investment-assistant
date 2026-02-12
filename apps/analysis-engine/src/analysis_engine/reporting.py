from __future__ import annotations

from pathlib import Path

import pandas as pd


def _format_contributions(row: pd.Series) -> str:
    contrib_items = []
    for col in row.index:
        if not col.startswith("contrib_"):
            continue
        factor = col.removeprefix("contrib_")
        contrib_items.append(f"{factor}={row.get(col)}")
    return ", ".join(contrib_items) if contrib_items else "n/a"


def export_daily_reports(run_date: str, fund_df: pd.DataFrame, stock_df: pd.DataFrame, top_n: int = 20) -> dict[str, str]:
    report_dir = Path("reports") / "daily" / run_date
    report_dir.mkdir(parents=True, exist_ok=True)

    fund_top = fund_df.head(top_n)
    stock_top = stock_df.head(top_n)

    fund_csv = report_dir / "fund_candidates.csv"
    stock_csv = report_dir / "stock_candidates.csv"
    fund_factor_csv = report_dir / "fund_factor_contributions.csv"
    stock_factor_csv = report_dir / "stock_factor_contributions.csv"
    summary_md = report_dir / "summary.md"

    fund_top.to_csv(fund_csv, index=False, encoding="utf-8-sig")
    stock_top.to_csv(stock_csv, index=False, encoding="utf-8-sig")
    fund_top.to_csv(fund_factor_csv, index=False, encoding="utf-8-sig")
    stock_top.to_csv(stock_factor_csv, index=False, encoding="utf-8-sig")

    summary = [
        f"# Daily Investment Candidates ({run_date})",
        "",
        f"- Fund candidates: {len(fund_top)}",
        f"- Stock candidates: {len(stock_top)}",
        "",
        "## Fund Top 5",
    ]

    if fund_top.empty:
        summary.append("- No fund data available")
    else:
        for _, row in fund_top.head(5).iterrows():
            summary.append(
                f"- {row.get('fund_code')} {row.get('fund_name')} | score={row.get('score_total')} | "
                f"contrib: {_format_contributions(row)}"
            )

    summary.append("")
    summary.append("## Stock Top 5")
    if stock_top.empty:
        summary.append("- No stock data available")
    else:
        for _, row in stock_top.head(5).iterrows():
            summary.append(
                f"- {row.get('symbol')} {row.get('stock_name')} | score={row.get('score_total')} | "
                f"contrib: {_format_contributions(row)}"
            )

    summary_md.write_text("\n".join(summary), encoding="utf-8")

    return {
        "fund_csv": str(fund_csv),
        "stock_csv": str(stock_csv),
        "fund_factor_csv": str(fund_factor_csv),
        "stock_factor_csv": str(stock_factor_csv),
        "summary_md": str(summary_md),
    }
