#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, TypeVar

import duckdb

TOOLS_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "data" / "db" / "local.duckdb"
DEFAULT_INDICATOR_CODE = "JS-DG-TRD-001"

if str(TOOLS_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOLS_ROOT))

try:
    from .json_safe import dump_json
except ImportError:  # pragma: no cover - script entrypoint
    from json_safe import dump_json


SectionValue = TypeVar("SectionValue")


def serialize(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def connect_db() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(DB_PATH), read_only=True)


def fetch_rows(conn: duckdb.DuckDBPyConnection, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    cursor = conn.execute(sql, params)
    columns = [item[0] for item in cursor.description]
    return [{column: serialize(value) for column, value in zip(columns, row)} for row in cursor.fetchall()]


def fetch_one_value(conn: duckdb.DuckDBPyConnection, sql: str, params: tuple[Any, ...] = ()) -> Any:
    row = conn.execute(sql, params).fetchone()
    return None if row is None else serialize(row[0])


def safe_section(
    errors: dict[str, str],
    section_key: str,
    fallback: SectionValue,
    loader: Callable[[], SectionValue],
) -> SectionValue:
    try:
        return loader()
    except Exception as exc:
        errors[section_key] = str(exc)
        return fallback


def batch_summary(conn: duckdb.DuckDBPyConnection, *, success_only: bool) -> dict[str, Any] | None:
    sql = """
        SELECT batch_id, batch_type, status, started_at, finished_at, note
        FROM log_batch
    """
    params: list[Any] = []
    if success_only:
        sql += " WHERE status = ?"
        params.append("SUCCESS")
    sql += " ORDER BY started_at DESC LIMIT 1"

    rows = fetch_rows(conn, sql, tuple(params))
    if not rows:
        return None
    row = rows[0]
    return {
        "batchId": row["batch_id"],
        "batchType": row["batch_type"],
        "status": row["status"],
        "startedAt": row["started_at"],
        "finishedAt": row["finished_at"],
        "note": row["note"],
    }


def page_stats(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    return {
        "units": int(fetch_one_value(conn, "SELECT COUNT(*) FROM md_unit WHERE md_status = ?", ("PUBLISHED",)) or 0),
        "stations": int(
            fetch_one_value(conn, "SELECT COUNT(*) FROM md_station WHERE md_status = ?", ("PUBLISHED",)) or 0
        ),
        "phases": int(
            fetch_one_value(conn, "SELECT COUNT(*) FROM md_site_phase WHERE md_status = ?", ("PUBLISHED",)) or 0
        ),
        "equipmentRows": int(
            fetch_one_value(conn, "SELECT COUNT(*) FROM md_equipment WHERE md_status = ?", ("PUBLISHED",)) or 0
        ),
        "pointsTotal": int(fetch_one_value(conn, "SELECT COUNT(*) FROM std_point_catalog") or 0),
        "pointsConfirmed": int(
            fetch_one_value(
                conn,
                "SELECT COUNT(*) FROM std_point_catalog WHERE mapping_status = ?",
                ("CONFIRMED",),
            )
            or 0
        ),
        "indicatorsConfigured": int(
            fetch_one_value(conn, "SELECT COUNT(DISTINCT indicator_code) FROM cfg_indicator") or 0
        ),
        "dictCodes": int(
            fetch_one_value(conn, "SELECT COUNT(*) FROM dict_code WHERE COALESCE(is_active, TRUE)") or 0
        ),
        "latestSuccessfulBatch": batch_summary(conn, success_only=True),
    }


def closed_loop_evidence(
    conn: duckdb.DuckDBPyConnection,
    *,
    indicator_code: str,
) -> list[dict[str, Any]]:
    rows = fetch_rows(
        conn,
        """
        WITH ranked_results AS (
            SELECT
                r.result_id,
                r.batch_id,
                r.station_code,
                COALESCE(ms.station_name, r.station_code) AS station_name,
                r.indicator_code,
                ci.indicator_name,
                r.value,
                r.unit,
                r.ts,
                r.result_status,
                r.created_at,
                ROW_NUMBER() OVER (
                    PARTITION BY r.station_code
                    ORDER BY r.ts DESC, r.created_at DESC, r.result_id DESC
                ) AS row_no
            FROM ts_indicator_result r
            JOIN cfg_indicator ci
              ON ci.indicator_code = r.indicator_code
             AND ci.version_no = r.version_no
            LEFT JOIN md_station ms
              ON ms.station_code = r.station_code
            WHERE r.indicator_code = ?
        ),
        ranked_lineage AS (
            SELECT
                l.result_id,
                l.source_point_id,
                l.role,
                ROW_NUMBER() OVER (
                    PARTITION BY l.result_id
                    ORDER BY
                        CASE WHEN COALESCE(l.role, '') = 'PRIMARY' THEN 0 ELSE 1 END,
                        l.created_at DESC,
                        l.lineage_id DESC
                ) AS row_no
            FROM ts_indicator_lineage l
            WHERE l.source_point_id IS NOT NULL
        )
        SELECT
            rr.station_code,
            rr.station_name,
            rr.indicator_code,
            rr.indicator_name,
            rr.value AS latest_value,
            rr.unit,
            rr.ts,
            rr.result_status,
            rl.source_point_id,
            CASE
                WHEN COALESCE(TRIM(pc.device_name), '') <> '' THEN pc.device_name
                WHEN COALESCE(TRIM(pc.signal_name), '') <> '' THEN pc.signal_name
                ELSE pc.point_name_std
            END AS physical_device_name,
            pc.signal_name,
            rr.batch_id
        FROM ranked_results rr
        LEFT JOIN ranked_lineage rl
          ON rl.result_id = rr.result_id
         AND rl.row_no = 1
        LEFT JOIN std_point_catalog pc
          ON pc.point_id = rl.source_point_id
        WHERE rr.row_no = 1
        ORDER BY rr.station_code
        """,
        (indicator_code,),
    )
    return [
        {
            "stationCode": row["station_code"],
            "stationName": row["station_name"],
            "indicatorCode": row["indicator_code"],
            "indicatorLabel": row["indicator_name"],
            "latestValue": row["latest_value"],
            "unit": row["unit"],
            "ts": row["ts"],
            "resultStatus": row["result_status"],
            "sourcePointId": row["source_point_id"],
            "physicalDeviceName": row["physical_device_name"],
            "signalName": row["signal_name"],
            "batchId": row["batch_id"],
        }
        for row in rows
    ]


def data_flow(conn: duckdb.DuckDBPyConnection, *, indicator_code: str) -> list[dict[str, Any]]:
    master_counts = [
        int(fetch_one_value(conn, "SELECT COUNT(*) FROM md_unit WHERE md_status = ?", ("PUBLISHED",)) or 0),
        int(fetch_one_value(conn, "SELECT COUNT(*) FROM md_station WHERE md_status = ?", ("PUBLISHED",)) or 0),
        int(fetch_one_value(conn, "SELECT COUNT(*) FROM md_site_phase WHERE md_status = ?", ("PUBLISHED",)) or 0),
        int(fetch_one_value(conn, "SELECT COUNT(*) FROM md_equipment WHERE md_status = ?", ("PUBLISHED",)) or 0),
    ]
    point_total = int(
        fetch_one_value(conn, "SELECT COUNT(*) FROM std_point_catalog WHERE indicator_code = ?", (indicator_code,)) or 0
    )
    point_confirmed = int(
        fetch_one_value(
            conn,
            """
            SELECT COUNT(*)
            FROM std_point_catalog
            WHERE indicator_code = ?
              AND mapping_status = ?
            """,
            (indicator_code, "CONFIRMED"),
        )
        or 0
    )
    raw_count = int(
        fetch_one_value(conn, "SELECT COUNT(*) FROM ts_raw_value WHERE indicator_code = ?", (indicator_code,)) or 0
    )
    result_count = int(
        fetch_one_value(conn, "SELECT COUNT(*) FROM ts_indicator_result WHERE indicator_code = ?", (indicator_code,)) or 0
    )
    ok_result_count = int(
        fetch_one_value(
            conn,
            """
            SELECT COUNT(*)
            FROM ts_indicator_result
            WHERE indicator_code = ?
              AND result_status IN (?, ?)
            """,
            (indicator_code, "OK", "SUCCESS"),
        )
        or 0
    )
    master_row_count = sum(master_counts)
    master_non_empty_tables = sum(1 for count in master_counts if count > 0)

    return [
        {
            "key": "master",
            "label": "主数据",
            "rowCount": master_row_count,
            "tableCount": 4,
            "status": "READY" if master_row_count and master_non_empty_tables == 4 else "PARTIAL" if master_row_count else "EMPTY",
            "jumpView": "master-data",
        },
        {
            "key": "point",
            "label": "测点目录",
            "rowCount": point_total,
            "status": "READY" if point_total and point_confirmed == point_total else "PARTIAL" if point_total else "EMPTY",
            "jumpView": "points",
        },
        {
            "key": "raw",
            "label": "原始时序",
            "rowCount": raw_count,
            "status": "READY" if raw_count > 0 else "EMPTY",
            "jumpView": "quality-check",
        },
        {
            "key": "result",
            "label": "指标结果",
            "rowCount": result_count,
            "status": "READY" if result_count and ok_result_count == result_count else "PARTIAL" if result_count else "EMPTY",
            "jumpView": "indicator-processing",
        },
    ]


def org_category_group(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    items = [
        {
            "key": "org-unit",
            "label": "三级单位",
            "recordCount": int(fetch_one_value(conn, "SELECT COUNT(*) FROM md_unit WHERE md_status = ?", ("PUBLISHED",)) or 0),
            "status": "READY",
            "targetTable": "md_unit",
            "jumpView": "master-data",
        },
        {
            "key": "org-station",
            "label": "场站",
            "recordCount": int(
                fetch_one_value(conn, "SELECT COUNT(*) FROM md_station WHERE md_status = ?", ("PUBLISHED",)) or 0
            ),
            "status": "READY",
            "targetTable": "md_station",
            "jumpView": "master-data",
        },
        {
            "key": "org-phase",
            "label": "分期",
            "recordCount": int(
                fetch_one_value(conn, "SELECT COUNT(*) FROM md_site_phase WHERE md_status = ?", ("PUBLISHED",)) or 0
            ),
            "status": "READY",
            "targetTable": "md_site_phase",
            "jumpView": "master-data",
        },
    ]
    for item in items:
        if item["recordCount"] <= 0:
            item["status"] = "EMPTY"
    return {"groupKey": "org", "groupLabel": "组织主数据", "items": items}


def equipment_category_group(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    rows = fetch_rows(
        conn,
        """
        SELECT source_sheet, COUNT(*) AS record_count
        FROM md_equipment
        WHERE md_status = ?
        GROUP BY source_sheet
        ORDER BY record_count DESC, source_sheet
        """,
        ("PUBLISHED",),
    )
    items = []
    for row in rows:
        raw_label = row["source_sheet"] or "未命名设备分组"
        label = raw_label.split("-", 1)[-1] if "-" in raw_label else raw_label
        items.append(
            {
                "key": f"equipment::{raw_label}",
                "label": label,
                "recordCount": row["record_count"],
                "status": "READY" if row["record_count"] else "EMPTY",
                "targetTable": "md_equipment",
                "jumpView": "master-data",
                "jumpEntityKey": f"equipment::{raw_label}",
            }
        )
    return {"groupKey": "equipment", "groupLabel": "设备主数据", "items": items}


def point_category_group(conn: duckdb.DuckDBPyConnection, *, indicator_code: str) -> dict[str, Any]:
    rows = fetch_rows(
        conn,
        """
        SELECT mapping_status, COUNT(*) AS record_count
        FROM std_point_catalog
        WHERE indicator_code = ?
        GROUP BY mapping_status
        ORDER BY record_count DESC, mapping_status
        """,
        (indicator_code,),
    )
    label_map = {
        "CONFIRMED": "已确认测点",
        "PENDING": "待补充测点",
        "UNMATCHED": "未匹配测点",
    }
    items = [
        {
            "key": "point-total",
            "label": "测点总数",
            "recordCount": int(
                fetch_one_value(conn, "SELECT COUNT(*) FROM std_point_catalog WHERE indicator_code = ?", (indicator_code,))
                or 0
            ),
            "status": "READY",
            "targetTable": "std_point_catalog",
            "jumpView": "points",
        }
    ]
    for row in rows:
        status = row["mapping_status"] or "UNKNOWN"
        items.append(
            {
                "key": f"point::{status.lower()}",
                "label": label_map.get(status, status),
                "recordCount": row["record_count"],
                "status": "READY" if row["record_count"] else "EMPTY",
                "targetTable": "std_point_catalog",
                "jumpView": "points",
            }
        )
    if items[0]["recordCount"] <= 0:
        items[0]["status"] = "EMPTY"
    return {"groupKey": "point", "groupLabel": "测点目录", "items": items}


def indicator_category_group(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    rows = fetch_rows(
        conn,
        """
        WITH latest_indicators AS (
            SELECT *,
                   ROW_NUMBER() OVER (
                       PARTITION BY indicator_code
                       ORDER BY effective_from DESC NULLS LAST, version_no DESC
                   ) AS row_no
            FROM cfg_indicator
        )
        SELECT
            li.indicator_code,
            li.indicator_name,
            li.status,
            COUNT(r.result_id) AS result_count
        FROM latest_indicators li
        LEFT JOIN ts_indicator_result r
          ON r.indicator_code = li.indicator_code
         AND r.version_no = li.version_no
        WHERE li.row_no = 1
        GROUP BY li.indicator_code, li.indicator_name, li.status
        ORDER BY li.indicator_code
        """
    )
    items = [
        {
            "key": row["indicator_code"],
            "label": row["indicator_name"],
            "recordCount": row["result_count"],
            "status": "READY" if row["result_count"] else "EMPTY",
            "targetTable": "cfg_indicator",
            "jumpView": "indicator-processing",
        }
        for row in rows
    ]
    return {"groupKey": "indicator", "groupLabel": "指标资产", "items": items}


def dict_category_group(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    rows = fetch_rows(
        conn,
        """
        SELECT dict_type, COUNT(*) AS record_count
        FROM dict_code
        WHERE COALESCE(is_active, TRUE)
        GROUP BY dict_type
        ORDER BY record_count DESC, dict_type
        """
    )
    items = [
        {
            "key": f"dict::{row['dict_type']}",
            "label": row["dict_type"],
            "recordCount": row["record_count"],
            "status": "READY" if row["record_count"] else "EMPTY",
            "targetTable": "dict_code",
            "jumpView": "master-data",
        }
        for row in rows
    ]
    return {"groupKey": "dict", "groupLabel": "字典资产", "items": items}


def asset_categories(conn: duckdb.DuckDBPyConnection, *, indicator_code: str) -> list[dict[str, Any]]:
    return [
        org_category_group(conn),
        equipment_category_group(conn),
        point_category_group(conn, indicator_code=indicator_code),
        indicator_category_group(conn),
        dict_category_group(conn),
    ]


def recent_batches(conn: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    rows = fetch_rows(
        conn,
        """
        SELECT batch_id, batch_type, status, started_at, finished_at, note
        FROM log_batch
        ORDER BY started_at DESC
        LIMIT 10
        """
    )
    return [
        {
            "batchId": row["batch_id"],
            "batchType": row["batch_type"],
            "status": row["status"],
            "startedAt": row["started_at"],
            "finishedAt": row["finished_at"],
            "note": row["note"],
        }
        for row in rows
    ]


def page_stats_fallback() -> dict[str, Any]:
    return {
        "units": 0,
        "stations": 0,
        "phases": 0,
        "equipmentRows": 0,
        "pointsTotal": 0,
        "pointsConfirmed": 0,
        "indicatorsConfigured": 0,
        "dictCodes": 0,
        "latestSuccessfulBatch": None,
    }


def resolve_payload(action: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    indicator_code = args.get("indicatorCode") or DEFAULT_INDICATOR_CODE
    if action != "overview":
        raise ValueError(f"unknown action: {action}")

    conn = connect_db()
    try:
        errors: dict[str, str] = {}
        return {
            "pageStats": safe_section(errors, "pageStats", page_stats_fallback(), lambda: page_stats(conn)),
            "closedLoopEvidence": safe_section(
                errors,
                "closedLoopEvidence",
                [],
                lambda: closed_loop_evidence(conn, indicator_code=indicator_code),
            ),
            "dataFlow": safe_section(errors, "dataFlow", [], lambda: data_flow(conn, indicator_code=indicator_code)),
            "assetCategories": safe_section(
                errors,
                "assetCategories",
                [],
                lambda: asset_categories(conn, indicator_code=indicator_code),
            ),
            "recentBatches": safe_section(errors, "recentBatches", [], lambda: recent_batches(conn)),
            "sectionErrors": errors,
            "generatedAt": datetime.now(timezone.utc).isoformat(),
        }
    finally:
        conn.close()


def api_response(action: str, args: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    args = args or {}
    try:
        payload = resolve_payload(action, args)
    except ValueError as exc:
        return 400, {"message": str(exc)}
    except Exception as exc:
        return 500, {"message": "Failed to read asset map overview from DuckDB.", "detail": str(exc)}
    return 200, payload


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("usage: asset_map_api.py <overview> [json-args]")

    action = sys.argv[1]
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    payload = resolve_payload(action, args)
    dump_json(payload, sys.stdout)


if __name__ == "__main__":
    main()
