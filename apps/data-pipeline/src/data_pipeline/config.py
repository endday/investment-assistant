from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

DEFAULT_FUND_COMPARE_COLUMN_MAP: dict[str, str] = {
    "fund_code": "基金代码",
    "fund_name": "基金简称",
    "fund_type": "基金类型",
    "scale_billion": "基金规模(亿)",
    "ret_1m": "近1月",
    "ret_3m": "近3月",
    "ret_6m": "近6月",
    "ret_1y": "近1年收益率",
    "ret_3y": "近3年收益率",
    "ret_5y": "近5年收益率",
    "ret_ytd": "今年来收益率",
    "ret_since_inception": "成立来收益率",
    "mdd_1y": "近1年最大回撤",
    "mdd_3y": "近3年最大回撤",
    "sharpe_1y": "近1年夏普比率",
    "sharpe_3y": "近3年夏普比率",
    "rank_pct": "同类排名百分位",
    "fee": "手续费",
    "nav": "单位净值",
    "manager": "基金经理",
    "company": "基金公司",
    "inception_date": "成立日期",
}


@dataclass(slots=True)
class PipelineConfig:
    run_date: date
    fund_type: str = "全部"
    min_scale: float = 1.0
    enrich_details: bool = False
    ret_1y_min: float | None = None
    ret_3y_min: float | None = None
    ret_5y_min: float | None = None
    limit: int | None = None
    workers: int = 4
    request_interval: float = 0.8
    request_jitter: float = 0.3
    base_dir: Path = Path("data")
    fund_compare_column_map: dict[str, str] = field(
        default_factory=lambda: dict(DEFAULT_FUND_COMPARE_COLUMN_MAP)
    )

    @property
    def raw_dir(self) -> Path:
        return self.base_dir / "raw"

    @property
    def curated_dir(self) -> Path:
        return self.base_dir / "curated"

    @property
    def warehouse_path(self) -> Path:
        return self.base_dir / "warehouse" / "fund_picker.duckdb"
