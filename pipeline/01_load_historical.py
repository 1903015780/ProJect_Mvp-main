"""
pipeline/01_load_historical.py
作用：导入 3 个试点场站的交易有功功率历史样例（CUR_022/CUR_037/CUR_053）
执行：python pipeline/01_load_historical.py
"""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "db" / "local.duckdb"
SOURCE_FILE = PROJECT_ROOT / "docs" / "1主数据初始化" / "测点-交易有功功率查询结果导出.xlsx"

TIME_COLUMN = "OCCUR_TIME"
CUR_COLUMNS = ("CUR_022", "CUR_037", "CUR_053")
INDICATOR_CODE = "JS-DG-TRD-001"


def next_run_id(step: str = "HIST") -> tuple[str, str]:
    run_id = f"RUN-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    return run_id, f"{run_id}-{step}"


def connect_db(db_path: Path | str = DB_PATH) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(db_path))


def insert_log_batch_start(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str,
    run_id: str,
    source_file: str,
    station_codes: str,
    indicator_codes: str,
    note: str,
) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO log_batch (
            batch_id, run_id, batch_type, source_file, data_source,
            station_codes, indicator_codes, started_at, status, note
        ) VALUES (?, ?, 'HIST_LOAD', ?, 'HIST', ?, ?, NOW(), 'RUNNING', ?)
        """,
        [batch_id, run_id, source_file, station_codes, indicator_codes, note],
    )


def finish_log_batch(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str,
    status: str,
    total_points: int = 0,
    ok_count: int = 0,
    err_count: int = 0,
    note: str = "",
) -> None:
    conn.execute(
        """
        UPDATE log_batch
           SET finished_at = NOW(),
               status = ?,
               total_points = ?,
               ok_count = ?,
               err_count = ?,
               note = ?
         WHERE batch_id = ?
        """,
        [status, total_points, ok_count, err_count, note, batch_id],
    )


def load_history_frame(source_file: Path | str = SOURCE_FILE) -> pd.DataFrame:
    df = pd.read_excel(source_file, sheet_name="sheet1", engine="openpyxl")
    df = df.dropna(how="all").copy()
    df.columns = [str(col).strip() for col in df.columns]

    missing_columns = [column for column in (TIME_COLUMN, *CUR_COLUMNS) if column not in df.columns]
    if missing_columns:
        raise ValueError(f"历史样例缺少关键列: {missing_columns}")

    df[TIME_COLUMN] = pd.to_datetime(df[TIME_COLUMN], errors="raise")
    return df[[TIME_COLUMN, *CUR_COLUMNS]].copy()


def load_point_mapping(conn: duckdb.DuckDBPyConnection) -> dict[str, dict[str, str]]:
    rows = conn.execute(
        """
        SELECT point_id, station_code, indicator_code, hist_table, hist_field
          FROM std_point_catalog
         WHERE indicator_code = ?
           AND UPPER(hist_field) IN (?, ?, ?)
        """,
        [INDICATOR_CODE, *CUR_COLUMNS],
    ).fetchall()

    mapping = {
        hist_field.upper(): {
            "point_id": point_id,
            "station_code": station_code,
            "indicator_code": indicator_code,
            "hist_table": hist_table,
            "hist_field": hist_field,
        }
        for point_id, station_code, indicator_code, hist_table, hist_field in rows
    }

    missing_columns = [column for column in CUR_COLUMNS if column not in mapping]
    if missing_columns:
        raise ValueError(f"标准测点目录缺少 TRD-001 映射: {missing_columns}")
    return mapping


def make_row_id(point_id: str, ts_value: pd.Timestamp) -> str:
    return f"HIST-{point_id}-{ts_value.strftime('%Y%m%d%H%M%S')}"


def build_insert_rows(
    df: pd.DataFrame,
    point_mapping: dict[str, dict[str, str]],
    *,
    batch_id: str,
) -> tuple[list[list[object]], dict[str, dict[str, object]]]:
    rows: list[list[object]] = []
    stats: dict[str, dict[str, object]] = {}

    for cur_column in CUR_COLUMNS:
        meta = point_mapping[cur_column]
        min_ts = df[TIME_COLUMN].min()
        max_ts = df[TIME_COLUMN].max()
        nonnull_count = int(df[cur_column].notna().sum())
        stats[cur_column] = {
            "point_id": meta["point_id"],
            "station_code": meta["station_code"],
            "rows": len(df),
            "nonnull": nonnull_count,
            "min_ts": min_ts,
            "max_ts": max_ts,
        }

        for record in df.itertuples(index=False):
            ts_value = getattr(record, TIME_COLUMN)
            raw_kw = getattr(record, cur_column)
            value_kw = None if pd.isna(raw_kw) else float(raw_kw)
            rows.append(
                [
                    make_row_id(meta["point_id"], ts_value),
                    meta["station_code"],
                    meta["indicator_code"],
                    meta["point_id"],
                    meta["hist_table"],
                    meta["hist_field"],
                    ts_value.to_pydatetime(),
                    value_kw,
                    "kW",
                    "RAW",
                    "HIST",
                    None,
                    batch_id,
                ]
            )
    return rows, stats


def run(db_path: Path | str = DB_PATH, source_file: Path | str = SOURCE_FILE) -> dict[str, object]:
    run_id, batch_id = next_run_id()
    conn = connect_db(db_path)
    station_codes = ""

    try:
        point_mapping = load_point_mapping(conn)
        station_codes = ",".join(sorted({meta["station_code"] for meta in point_mapping.values()}))
        insert_log_batch_start(
            conn,
            batch_id=batch_id,
            run_id=run_id,
            source_file=Path(source_file).name,
            station_codes=station_codes,
            indicator_codes=INDICATOR_CODE,
            note="导入交易有功功率历史样例（CUR_022/CUR_037/CUR_053）",
        )

        df = load_history_frame(source_file)
        insert_rows, stats = build_insert_rows(df, point_mapping, batch_id=batch_id)
        conn.executemany(
            """
            INSERT OR REPLACE INTO ts_raw_value (
                id, station_code, indicator_code, point_id, hist_table, hist_field,
                ts, value, unit, value_type, data_source, quality_flag, batch_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            insert_rows,
        )

        note = "; ".join(
            f"{column}:{detail['station_code']} rows={detail['rows']} nonnull={detail['nonnull']}"
            for column, detail in stats.items()
        )
        finish_log_batch(
            conn,
            batch_id=batch_id,
            status="SUCCESS",
            total_points=len(insert_rows),
            ok_count=len(insert_rows),
            err_count=0,
            note=note,
        )
        return {"batch_id": batch_id, "rows_written": len(insert_rows), "stats": stats}
    except Exception as exc:
        if station_codes:
            finish_log_batch(
                conn,
                batch_id=batch_id,
                status="FAILED",
                total_points=0,
                ok_count=0,
                err_count=1,
                note=str(exc),
            )
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-path", default=str(DB_PATH))
    parser.add_argument("--source-file", default=str(SOURCE_FILE))
    args = parser.parse_args()
    print(run(args.db_path, args.source_file))
