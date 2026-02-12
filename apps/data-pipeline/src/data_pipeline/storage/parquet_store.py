from __future__ import annotations

from pathlib import Path

import pandas as pd


class ParquetStore:
    def __init__(self, base_dir: Path) -> None:
        self.base_dir = base_dir

    def write(self, frame: pd.DataFrame, layer: str, dataset: str, run_date: str, source: str = "akshare") -> Path:
        output_dir = self.base_dir / layer / f"dataset={dataset}" / f"date={run_date}" / f"source={source}"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / "part-000.parquet"
        frame.to_parquet(output_path, index=False)
        return output_path
