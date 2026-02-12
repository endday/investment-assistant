from __future__ import annotations

from enum import Enum
from pathlib import Path
from uuid import uuid4

import duckdb
import pandas as pd


class ErrorType(str, Enum):
    NETWORK_ERROR = "NETWORK_ERROR"
    RATE_LIMIT = "RATE_LIMIT"
    DATA_ERROR = "DATA_ERROR"
    TIMEOUT = "TIMEOUT"
    UNKNOWN = "UNKNOWN"


def classify_error_message(error_message: str | None) -> ErrorType:
    if not error_message:
        return ErrorType.UNKNOWN
    normalized = error_message.lower()
    if any(token in normalized for token in ("rate limit", "too many requests", "429", "频率", "限流", "限速")):
        return ErrorType.RATE_LIMIT
    if any(token in normalized for token in ("timeout", "timed out", "超时", "read timed out", "connect timeout")):
        return ErrorType.TIMEOUT
    if any(
        token in normalized
        for token in (
            "connection",
            "network",
            "dns",
            "unreachable",
            "reset by peer",
            "连接",
            "网络",
            "远程主机",
        )
    ):
        return ErrorType.NETWORK_ERROR
    if any(
        token in normalized
        for token in (
            "parse",
            "json",
            "decode",
            "schema",
            "column",
            "keyerror",
            "valueerror",
            "typeerror",
            "格式",
            "解析",
            "字段",
        )
    ):
        return ErrorType.DATA_ERROR
    return ErrorType.UNKNOWN


class Warehouse:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(str(self.db_path))

    def init_tables(self) -> None:
        with self._connect() as con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS fund_metrics_daily (
                    fund_code VARCHAR,
                    fund_name VARCHAR,
                    fund_type VARCHAR,
                    run_date DATE,
                    ret_1m DOUBLE,
                    ret_3m DOUBLE,
                    ret_6m DOUBLE,
                    ret_1y DOUBLE,
                    ret_3y DOUBLE,
                    ret_5y DOUBLE,
                    ret_ytd DOUBLE,
                    ret_since_inception DOUBLE,
                    fee DOUBLE,
                    nav DOUBLE,
                    scale_billion DOUBLE,
                    mdd_1y DOUBLE,
                    mdd_3y DOUBLE,
                    sharpe_1y DOUBLE,
                    sharpe_3y DOUBLE,
                    rank_pct DOUBLE,
                    manager VARCHAR,
                    company VARCHAR,
                    inception_date VARCHAR,
                    source VARCHAR,
                    fetch_status VARCHAR
                )
                """
            )
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS stock_quotes_daily (
                    symbol VARCHAR,
                    stock_name VARCHAR,
                    run_date DATE,
                    close_price DOUBLE,
                    pct_change DOUBLE,
                    volume DOUBLE,
                    source VARCHAR,
                    fetch_status VARCHAR
                )
                """
            )
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS fetch_failures (
                    failure_id VARCHAR,
                    asset_type VARCHAR,
                    symbol VARCHAR,
                    run_date DATE,
                    stage VARCHAR,
                    error_message VARCHAR,
                    error_type VARCHAR,
                    resolved BOOLEAN DEFAULT FALSE,
                    retry_count INTEGER DEFAULT 0,
                    last_retry_at TIMESTAMP,
                    created_at TIMESTAMP DEFAULT current_timestamp
                )
                """
            )
            con.execute("ALTER TABLE fetch_failures ADD COLUMN IF NOT EXISTS failure_id VARCHAR")
            con.execute("ALTER TABLE fetch_failures ADD COLUMN IF NOT EXISTS resolved BOOLEAN DEFAULT FALSE")
            con.execute("ALTER TABLE fetch_failures ADD COLUMN IF NOT EXISTS retry_count INTEGER DEFAULT 0")
            con.execute("ALTER TABLE fetch_failures ADD COLUMN IF NOT EXISTS last_retry_at TIMESTAMP")
            con.execute("ALTER TABLE fetch_failures ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT current_timestamp")
            con.execute("ALTER TABLE fetch_failures ADD COLUMN IF NOT EXISTS error_type VARCHAR")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS ret_1m DOUBLE")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS ret_3m DOUBLE")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS ret_6m DOUBLE")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS ret_ytd DOUBLE")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS fee DOUBLE")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS nav DOUBLE")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS mdd_1y DOUBLE")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS mdd_3y DOUBLE")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS sharpe_1y DOUBLE")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS sharpe_3y DOUBLE")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS rank_pct DOUBLE")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS manager VARCHAR")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS company VARCHAR")
            con.execute("ALTER TABLE fund_metrics_daily ADD COLUMN IF NOT EXISTS inception_date VARCHAR")

    def replace_table_from_frame(self, table: str, frame: pd.DataFrame) -> None:
        if frame.empty:
            return
        cols = list(frame.columns)
        col_clause = ", ".join(cols)
        with self._connect() as con:
            con.register("input_frame", frame)
            if table == "fund_metrics_daily":
                con.execute(
                    """
                    DELETE FROM fund_metrics_daily t
                    USING input_frame i
                    WHERE t.run_date = i.run_date AND t.fund_code = i.fund_code
                    """
                )
            elif table == "stock_quotes_daily":
                con.execute(
                    """
                    DELETE FROM stock_quotes_daily t
                    USING input_frame i
                    WHERE t.run_date = i.run_date AND t.symbol = i.symbol
                    """
                )
            else:
                con.execute(f"DELETE FROM {table} WHERE run_date = ?", [str(frame["run_date"].iloc[0])])
            con.execute(f"INSERT INTO {table} ({col_clause}) SELECT {col_clause} FROM input_frame")

    def append_failures(self, frame: pd.DataFrame) -> None:
        if frame.empty:
            return
        insert_frame = frame.copy()
        if "failure_id" not in insert_frame.columns:
            insert_frame["failure_id"] = [str(uuid4()) for _ in range(len(insert_frame))]
        if "error_type" not in insert_frame.columns:
            insert_frame["error_type"] = insert_frame["error_message"].map(
                lambda msg: classify_error_message(str(msg) if msg is not None else None).value
            )
        else:
            valid_error_types = {item.value for item in ErrorType}
            insert_frame["error_type"] = insert_frame.apply(
                lambda row: (
                    str(row["error_type"])
                    if str(row["error_type"]) in valid_error_types
                    else classify_error_message(str(row.get("error_message"))).value
                ),
                axis=1,
            )
        insert_frame["resolved"] = False
        insert_frame["retry_count"] = 0
        if "last_retry_at" not in insert_frame.columns:
            insert_frame["last_retry_at"] = None
        with self._connect() as con:
            con.register("failure_frame", insert_frame)
            con.execute(
                """
                INSERT INTO fetch_failures (
                    failure_id, asset_type, symbol, run_date, stage, error_message, error_type, resolved, retry_count, last_retry_at
                )
                SELECT
                    failure_id, asset_type, symbol, run_date, stage, error_message, error_type, resolved, retry_count, last_retry_at
                FROM failure_frame
                """
            )

    def fetch_pending_failures(
        self,
        run_date: str,
        limit: int = 200,
        error_types: list[ErrorType] | None = None,
    ) -> pd.DataFrame:
        params: list[object] = [run_date]
        query = """
            SELECT failure_id, asset_type, symbol, run_date, stage, error_message, error_type, retry_count
            FROM fetch_failures
            WHERE run_date = ? AND resolved = FALSE
        """
        if error_types:
            placeholders = ", ".join("?" for _ in error_types)
            query += f" AND error_type IN ({placeholders})"
            params.extend([item.value for item in error_types])
        query += """
            ORDER BY created_at ASC
            LIMIT ?
        """
        params.append(limit)
        with self._connect() as con:
            return con.execute(query, params).fetch_df()

    def ensure_failure_ids(self) -> None:
        with self._connect() as con:
            con.execute(
                """
                UPDATE fetch_failures
                SET failure_id = CAST(uuid() AS VARCHAR)
                WHERE failure_id IS NULL OR failure_id = ''
                """
            )

    def mark_failures_resolved(self, failure_ids: list[str]) -> None:
        if not failure_ids:
            return
        ids_df = pd.DataFrame({"failure_id": failure_ids})
        with self._connect() as con:
            con.register("ids_df", ids_df)
            con.execute(
                """
                UPDATE fetch_failures
                SET resolved = TRUE, retry_count = retry_count + 1, last_retry_at = current_timestamp
                WHERE failure_id IN (SELECT failure_id FROM ids_df)
                """
            )

    def increase_retry_count(self, failure_ids: list[str]) -> None:
        if not failure_ids:
            return
        ids_df = pd.DataFrame({"failure_id": failure_ids})
        with self._connect() as con:
            con.register("ids_df", ids_df)
            con.execute(
                """
                UPDATE fetch_failures
                SET retry_count = retry_count + 1, last_retry_at = current_timestamp
                WHERE failure_id IN (SELECT failure_id FROM ids_df)
                """
            )

    def load_table_for_date(self, table: str, run_date: str) -> pd.DataFrame:
        with self._connect() as con:
            return con.execute(f"SELECT * FROM {table} WHERE run_date = ?", [run_date]).fetch_df()

    def unresolved_failure_counts(self, run_date: str) -> dict[str, int]:
        with self._connect() as con:
            rows = con.execute(
                """
                SELECT asset_type, COUNT(*) AS c
                FROM fetch_failures
                WHERE run_date = ? AND resolved = FALSE
                GROUP BY asset_type
                """,
                [run_date],
            ).fetchall()
        result = {"fund": 0, "stock": 0}
        for asset_type, count in rows:
            if asset_type in result:
                result[asset_type] = int(count)
        return result
