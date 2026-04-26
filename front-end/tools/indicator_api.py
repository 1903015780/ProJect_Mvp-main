#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

TOOLS_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "data" / "db" / "local.duckdb"
EXCEL_PATH = PROJECT_ROOT / "docs" / "2原始数据加载" / "指标体系梳理V3.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
INDICATOR_CODE = "JS-DG-TRD-001"
DERIVED_INDICATOR_CODE = "JS-DG-TRD-001-H1"
SUPPORTED_INDICATOR_CODES = (INDICATOR_CODE, DERIVED_INDICATOR_CODE)

if str(TOOLS_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOLS_ROOT))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

try:
    from .json_safe import dump_json  # noqa: E402
except ImportError:  # pragma: no cover - script entrypoint
    from json_safe import dump_json  # noqa: E402
from point_display import enrich_point_display, load_station_display_map  # noqa: E402
from pipeline.indicator_batch.service import (  # noqa: E402
    DEFAULT_SOURCE_FILE,
    DERIVED_TOTAL_SCOPE_KEY,
    DERIVED_WINDOW_END,
    DERIVED_WINDOW_START,
    EXPECTED_BINDINGS,
    IndicatorBatchError,
    execute_task,
)


def serialize(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def connect_db(*, read_only: bool = True) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(DB_PATH), read_only=read_only)


def fetch_rows(conn: duckdb.DuckDBPyConnection, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    cursor = conn.execute(sql, params)
    columns = [item[0] for item in cursor.description]
    return [{column: serialize(value) for column, value in zip(columns, row)} for row in cursor.fetchall()]


def fetch_one(conn: duckdb.DuckDBPyConnection, sql: str, params: tuple[Any, ...] = ()) -> Any:
    row = conn.execute(sql, params).fetchone()
    if row is None:
        return None
    if len(row) == 1:
        return serialize(row[0])
    return [serialize(item) for item in row]


def safe_divisor(value: Any) -> int:
    return int(value or 0)


def build_point_display_maps(
    conn: duckdb.DuckDBPyConnection,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    rows = fetch_rows(
        conn,
        """
        SELECT *
        FROM std_point_catalog
        WHERE indicator_code = ?
        ORDER BY station_code, point_id
        """,
        (INDICATOR_CODE,),
    )
    station_display_map = load_station_display_map(conn)
    point_map: dict[str, dict[str, Any]] = {}
    station_map: dict[str, dict[str, Any]] = {}

    for row in rows:
        enriched = enrich_point_display(row, station_display_map)
        point_display_name = enriched.get("display_name")
        unique_identifier = enriched.get("unique_identifier")
        station_display_name = enriched.get("station_display_name")
        payload = {
            "pointId": row["point_id"],
            "pointDisplayName": point_display_name,
            "pointUniqueId": unique_identifier,
            "pointLabel": unique_identifier or point_display_name or row["point_id"],
            "stationCode": row["station_code"],
            "stationDisplayName": station_display_name,
            "scopeDisplayName": station_display_name or row["station_code"],
            "dispatchDisplayName": enriched.get("dispatch_display_name"),
            "tradingDisplayName": enriched.get("trading_display_name"),
        }
        point_map[row["point_id"]] = payload
        station_map[row["station_code"]] = payload

    return point_map, station_map


def load_indicator_excel() -> dict[str, Any]:
    if not EXCEL_PATH.exists():
        return {
            "basicInfo": {},
            "sourceTrace": None,
            "dimensionGroups": [],
            "excelAvailable": False,
        }

    basic_df = pd.read_excel(EXCEL_PATH, sheet_name="指标体系表")
    source_df = pd.read_excel(EXCEL_PATH, sheet_name="来源追溯")
    dimension_df = pd.read_excel(EXCEL_PATH, sheet_name="维度明细")

    basic_match = basic_df[basic_df["指标编码"] == INDICATOR_CODE]
    source_match = source_df[source_df["指标编码"] == INDICATOR_CODE]
    dimension_match = dimension_df[dimension_df["指标编码"] == INDICATOR_CODE]

    basic_row = basic_match.iloc[0].to_dict() if not basic_match.empty else {}
    source_row = source_match.iloc[0].to_dict() if not source_match.empty else None

    grouped_dimensions: list[dict[str, Any]] = []
    if not dimension_match.empty:
        for dimension_name, group in dimension_match.groupby("维度名称", dropna=False):
            values = [str(value) for value in group["维度值"].dropna().tolist()]
            grouped_dimensions.append(
                {
                    "dimensionName": str(dimension_name) if pd.notna(dimension_name) else "未命名维度",
                    "valueCount": len(values),
                    "previewValues": values[:8],
                }
            )

    return {
        "basicInfo": {key: serialize(value) for key, value in basic_row.items()},
        "sourceTrace": {key: serialize(value) for key, value in source_row.items()} if source_row else None,
        "dimensionGroups": grouped_dimensions,
        "excelAvailable": True,
    }


def bound_source_field_examples(bindings: list[dict[str, Any]]) -> list[str]:
    examples: list[str] = []
    for binding in bindings:
        hist_table = binding.get("histTable")
        hist_field = binding.get("histField")
        if not hist_table or not hist_field:
            continue
        examples.append(f"{hist_table}.{hist_field}")
    return examples


def latest_indicator_row_for(conn: duckdb.DuckDBPyConnection, indicator_code: str) -> dict[str, Any] | None:
    rows = fetch_rows(
        conn,
        """
        SELECT *
        FROM cfg_indicator
        WHERE indicator_code = ?
        ORDER BY effective_from DESC NULLS LAST, version_no DESC
        LIMIT 1
        """,
        (indicator_code,),
    )
    return rows[0] if rows else None


def latest_indicator_row(conn: duckdb.DuckDBPyConnection) -> dict[str, Any] | None:
    return latest_indicator_row_for(conn, INDICATOR_CODE)


def list_items(conn: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for indicator_code in SUPPORTED_INDICATOR_CODES:
        indicator = latest_indicator_row_for(conn, indicator_code)
        binding_count = safe_divisor(
            fetch_one(conn, "SELECT COUNT(*) FROM cfg_indicator_binding WHERE indicator_code = ?", (indicator_code,))
        )
        result_count = safe_divisor(
            fetch_one(conn, "SELECT COUNT(*) FROM ts_indicator_result WHERE indicator_code = ?", (indicator_code,))
        )
        lineage_count = safe_divisor(
            fetch_one(
                conn,
                "SELECT COUNT(*) FROM ts_indicator_lineage l JOIN ts_indicator_result r ON r.result_id = l.result_id WHERE r.indicator_code = ?",
                (indicator_code,),
            )
        )
        latest_batch = latest_execution_batch_for(conn, indicator_code, success_only=False)
        latest_success = latest_execution_batch_for(conn, indicator_code, success_only=True)
        raw_count = (
            safe_divisor(fetch_one(conn, "SELECT COUNT(*) FROM ts_raw_value WHERE indicator_code = ?", (indicator_code,)))
            if indicator_code == INDICATOR_CODE
            else 0
        )

        display_status = "未执行样例批次"
        if latest_batch:
            display_status = "最近批次失败" if latest_batch["status"] != "SUCCESS" else "已产出结果"
        elif raw_count > 0 or indicator_code == DERIVED_INDICATOR_CODE:
            display_status = "待执行加工"

        items.append(
            {
                "indicatorCode": indicator_code,
                "indicatorName": indicator["indicator_name"] if indicator else indicator_code,
                "businessDomain": indicator["business_domain"] if indicator else "TRADING",
                "status": indicator["status"] if indicator else "ACTIVE",
                "calcMode": indicator["calc_mode"] if indicator else "DIRECT",
                "bindingCount": binding_count,
                "rawValueCount": raw_count,
                "resultCount": result_count,
                "lineageCount": lineage_count,
                "latestBatchId": latest_batch["batchId"] if latest_batch else None,
                "latestSuccessBatchId": latest_success["batchId"] if latest_success else None,
                "displayStatus": display_status,
            }
        )
    return items


def latest_execution_batch_for(
    conn: duckdb.DuckDBPyConnection,
    indicator_code: str,
    *,
    success_only: bool,
) -> dict[str, Any] | None:
    sql = """
        SELECT batch_id, run_id, batch_type, status, started_at, finished_at, ok_count, err_count, note
        FROM log_batch
        WHERE batch_type = 'INDICATOR_TASK'
          AND indicator_codes LIKE ?
    """
    params: list[Any] = [f"%{indicator_code}%"]
    if success_only:
        sql += " AND status = 'SUCCESS'"
    sql += " ORDER BY started_at DESC LIMIT 1"
    rows = fetch_rows(conn, sql, tuple(params))
    if not rows:
        return None
    row = rows[0]
    return {
        "batchId": row["batch_id"],
        "runId": row["run_id"],
        "taskLabel": row["batch_type"],
        "status": row["status"],
        "startedAt": row["started_at"],
        "finishedAt": row["finished_at"],
        "okCount": row["ok_count"],
        "errCount": row["err_count"],
        "note": row["note"],
    }


def latest_execution_batch(conn: duckdb.DuckDBPyConnection, *, success_only: bool) -> dict[str, Any] | None:
    return latest_execution_batch_for(conn, INDICATOR_CODE, success_only=success_only)


def execution_records_for(conn: duckdb.DuckDBPyConnection, indicator_code: str) -> list[dict[str, Any]]:
    rows = fetch_rows(
        conn,
        """
        SELECT batch_id, run_id, source_file, status, started_at, finished_at, ok_count, err_count, note
        FROM log_batch
        WHERE batch_type = 'INDICATOR_TASK'
          AND indicator_codes LIKE ?
        ORDER BY started_at DESC
        """,
        (f"%{indicator_code}%",),
    )
    return [
        {
            "batchId": row["batch_id"],
            "runId": row["run_id"],
            "taskLabel": row["source_file"],
            "status": row["status"],
            "startedAt": row["started_at"],
            "finishedAt": row["finished_at"],
            "okCount": row["ok_count"],
            "errCount": row["err_count"],
            "note": row["note"],
        }
        for row in rows
    ]


def execution_records(conn: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    return execution_records_for(conn, INDICATOR_CODE)


def decode_json_field(value: Any, *, fallback: Any) -> Any:
    if value in (None, ""):
        return fallback
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback


def execution_record_for(conn: duckdb.DuckDBPyConnection, indicator_code: str, batch_id: str) -> dict[str, Any] | None:
    rows = fetch_rows(
        conn,
        """
        SELECT batch_id, run_id, source_file, status, started_at, finished_at, ok_count, err_count, note
        FROM log_batch
        WHERE batch_type = 'INDICATOR_TASK'
          AND indicator_codes LIKE ?
          AND batch_id = ?
        LIMIT 1
        """,
        (f"%{indicator_code}%", batch_id),
    )
    if not rows:
        return None
    row = rows[0]
    return {
        "batchId": row["batch_id"],
        "runId": row["run_id"],
        "taskLabel": row["source_file"],
        "status": row["status"],
        "startedAt": row["started_at"],
        "finishedAt": row["finished_at"],
        "okCount": row["ok_count"],
        "errCount": row["err_count"],
        "note": row["note"],
    }


def execution_record(conn: duckdb.DuckDBPyConnection, batch_id: str) -> dict[str, Any] | None:
    return execution_record_for(conn, INDICATOR_CODE, batch_id)


def stored_batch_result_for(conn: duckdb.DuckDBPyConnection, indicator_code: str, batch_id: str) -> dict[str, Any] | None:
    rows = fetch_rows(
        conn,
        """
        SELECT
          batch_id,
          indicator_code,
          task_name,
          result_batch_id,
          status,
          result_row_count,
          result_station_count,
          lineage_row_count,
          result_min_ts,
          result_max_ts,
          result_unit,
          result_status_summary,
          step_results_json,
          acceptance_json,
          report_path,
          acceptance_report_path
        FROM log_batch_result
        WHERE batch_id = ?
          AND indicator_code = ?
        LIMIT 1
        """,
        (batch_id, indicator_code),
    )
    if not rows:
        return None
    row = rows[0]
    return {
        "batchId": row["batch_id"],
        "indicatorCode": row["indicator_code"],
        "taskName": row["task_name"],
        "status": row["status"],
        "resultBatchId": row["result_batch_id"],
        "resultRowCount": safe_divisor(row["result_row_count"]),
        "resultStationCount": safe_divisor(row["result_station_count"]),
        "lineageRowCount": safe_divisor(row["lineage_row_count"]),
        "resultMinTs": row["result_min_ts"],
        "resultMaxTs": row["result_max_ts"],
        "resultUnit": row["result_unit"],
        "resultStatusSummary": row["result_status_summary"],
        "stepResults": decode_json_field(row["step_results_json"], fallback={}),
        "acceptance": decode_json_field(row["acceptance_json"], fallback=[]),
        "reportPath": row["report_path"],
        "acceptanceReportPath": row["acceptance_report_path"],
    }


def stored_batch_result(conn: duckdb.DuckDBPyConnection, batch_id: str) -> dict[str, Any] | None:
    return stored_batch_result_for(conn, INDICATOR_CODE, batch_id)


def mixed_unit_label(conn: duckdb.DuckDBPyConnection, indicator_code: str, batch_id: str | None = None) -> str | None:
    sql = "SELECT DISTINCT unit FROM ts_indicator_result WHERE indicator_code = ?"
    params: list[Any] = [indicator_code]
    if batch_id:
        sql += " AND batch_id = ?"
        params.append(batch_id)
    units = sorted(
        unit
        for (unit,) in conn.execute(sql, params).fetchall()
        if unit not in (None, "")
    )
    if not units:
        return None
    if len(units) == 1:
        return units[0]
    return " / ".join(units)


def derived_window_payload() -> dict[str, str]:
    return {
        "windowStart": DERIVED_WINDOW_START.isoformat(sep=" "),
        "windowEnd": DERIVED_WINDOW_END.isoformat(sep=" "),
        "label": f"{DERIVED_WINDOW_START.isoformat(sep=' ')} → {DERIVED_WINDOW_END.isoformat(sep=' ')}",
    }


def derived_station_results(
    conn: duckdb.DuckDBPyConnection,
    batch_id: str | None,
    station_map: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    if not batch_id:
        return []
    rows = fetch_rows(
        conn,
        """
        SELECT result_id, station_code, scope_key, ts, value, unit, result_status, quality_summary, batch_id
          FROM ts_indicator_result
         WHERE indicator_code = ?
           AND batch_id = ?
           AND scope_type = 'station'
         ORDER BY station_code
        """,
        (DERIVED_INDICATOR_CODE, batch_id),
    )
    return [
        {
            "resultId": row["result_id"],
            "stationCode": row["station_code"],
            "stationDisplayName": station_map.get(row["station_code"], {}).get("stationDisplayName"),
            "scopeKey": row["scope_key"],
            "scopeDisplayName": station_map.get(row["station_code"], {}).get("scopeDisplayName", row["scope_key"]),
            "ts": row["ts"],
            "value": row["value"],
            "unit": row["unit"],
            "resultStatus": row["result_status"],
            "qualitySummary": row["quality_summary"],
            "batchId": row["batch_id"],
        }
        for row in rows
    ]


def derived_total_result(
    conn: duckdb.DuckDBPyConnection,
    batch_id: str | None,
) -> dict[str, Any] | None:
    if not batch_id:
        return None
    rows = fetch_rows(
        conn,
        """
        SELECT result_id, station_code, scope_key, ts, value, unit, result_status, quality_summary, batch_id
          FROM ts_indicator_result
         WHERE indicator_code = ?
           AND batch_id = ?
           AND scope_type = 'portfolio_total'
         LIMIT 1
        """,
        (DERIVED_INDICATOR_CODE, batch_id),
    )
    if not rows:
        return None
    row = rows[0]
    return {
        "resultId": row["result_id"],
        "stationCode": row["station_code"],
        "stationDisplayName": "楼王+大有+海翔",
        "scopeKey": row["scope_key"],
        "scopeDisplayName": "三场站汇总",
        "ts": row["ts"],
        "value": row["value"],
        "unit": row["unit"],
        "resultStatus": row["result_status"],
        "qualitySummary": row["quality_summary"],
        "batchId": row["batch_id"],
    }


def derived_lineage_samples(
    conn: duckdb.DuckDBPyConnection,
    batch_id: str | None,
    station_map: dict[str, dict[str, Any]],
    *,
    limit: int = 60,
) -> list[dict[str, Any]]:
    if not batch_id:
        return []
    rows = fetch_rows(
        conn,
        """
        SELECT
          l.lineage_id,
          l.result_id,
          l.source_entity_type,
          l.source_batch_id,
          l.source_result_id,
          l.source_indicator_code,
          l.source_point_id,
          l.source_hist_table,
          l.source_hist_field,
          l.source_ts,
          l.source_value,
          l.source_unit,
          l.normalized_value,
          l.role,
          l.transform_expr,
          l.applied_formula_fragment,
          r.station_code,
          r.scope_type,
          r.scope_key,
          r.ts AS result_ts,
          r.value AS result_value,
          r.unit AS result_unit
        FROM ts_indicator_lineage l
        JOIN ts_indicator_result r
          ON r.result_id = l.result_id
        WHERE r.indicator_code = ?
          AND r.batch_id = ?
        ORDER BY r.scope_type, r.station_code, l.source_ts, l.lineage_id
        LIMIT ?
        """,
        (DERIVED_INDICATOR_CODE, batch_id, limit),
    )
    return [
        {
            "lineageId": row["lineage_id"],
            "resultId": row["result_id"],
            "stationCode": row["station_code"],
            "stationDisplayName": station_map.get(row["station_code"], {}).get("stationDisplayName", "三场站汇总"),
            "sourceBatchId": row["source_batch_id"],
            "sourcePointId": row["source_point_id"],
            "sourcePointDisplayName": None,
            "sourcePointUniqueId": None,
            "sourcePointLabel": row["source_point_id"],
            "sourceEntityType": row["source_entity_type"],
            "sourceResultId": row["source_result_id"],
            "sourceIndicatorCode": row["source_indicator_code"],
            "sourceHistTable": row["source_hist_table"],
            "sourceHistField": row["source_hist_field"],
            "sourceTs": row["source_ts"],
            "sourceValue": row["source_value"],
            "sourceUnit": row["source_unit"],
            "normalizedValue": row["normalized_value"],
            "role": row["role"],
            "transformExpr": row["transform_expr"],
            "appliedFormulaFragment": row["applied_formula_fragment"],
            "resultTs": row["result_ts"],
            "resultValue": row["result_value"],
            "resultUnit": row["result_unit"],
            "scopeType": row["scope_type"],
            "scopeKey": row["scope_key"],
        }
        for row in rows
    ]


def binding_rows(
    conn: duckdb.DuckDBPyConnection,
    point_map: dict[str, dict[str, Any]] | None = None,
    station_map: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    point_map = point_map or {}
    station_map = station_map or {}
    rows = fetch_rows(
        conn,
        """
        SELECT
          b.binding_id,
          b.scope_key,
          b.point_id,
          b.point_role,
          b.hist_table,
          b.hist_field,
          b.rt_point_id,
          b.convert_expr,
          b.mapping_status,
          p.point_name_std,
          p.station_code
        FROM cfg_indicator_binding b
        LEFT JOIN std_point_catalog p
          ON p.point_id = b.point_id
        WHERE b.indicator_code = ?
        ORDER BY b.scope_key, b.binding_id
        """,
        (INDICATOR_CODE,),
    )
    if rows:
        return [
            {
                "bindingId": row["binding_id"],
                "scopeKey": row["scope_key"],
                "pointId": row["point_id"],
                "pointDisplayName": point_map.get(row["point_id"], {}).get("pointDisplayName"),
                "pointUniqueId": point_map.get(row["point_id"], {}).get("pointUniqueId"),
                "pointLabel": point_map.get(row["point_id"], {}).get("pointLabel", row["point_id"]),
                "stationCode": row["station_code"],
                "stationDisplayName": station_map.get(row["station_code"], {}).get("stationDisplayName"),
                "scopeDisplayName": station_map.get(row["station_code"], {}).get("scopeDisplayName", row["scope_key"]),
                "pointRole": row["point_role"],
                "histTable": row["hist_table"],
                "histField": row["hist_field"],
                "rtPointId": row["rt_point_id"],
                "convertExpr": row["convert_expr"],
                "mappingStatus": row["mapping_status"],
            }
            for row in rows
        ]

    fallback_rows = fetch_rows(
        conn,
        """
        SELECT station_code, point_id, point_name_std, point_role, hist_table, hist_field, rt_point_id
        FROM std_point_catalog
        WHERE indicator_code = ?
        ORDER BY station_code, point_id
        """,
        (INDICATOR_CODE,),
    )
    fallback_by_station = {row["station_code"]: row for row in fallback_rows}
    fallback: list[dict[str, Any]] = []
    for station_code, expected in EXPECTED_BINDINGS.items():
        point_row = fallback_by_station.get(station_code)
        point_display = point_map.get(point_row["point_id"]) if point_row else None
        station_display = station_map.get(station_code, {})
        fallback.append(
            {
                "bindingId": expected["binding_id"],
                "scopeKey": station_code,
                "pointId": point_row["point_id"] if point_row else expected["point_id"],
                "pointDisplayName": point_display.get("pointDisplayName") if point_display else None,
                "pointUniqueId": point_display.get("pointUniqueId") if point_display else None,
                "pointLabel": (
                    point_display.get("pointLabel")
                    if point_display
                    else (point_row["point_id"] if point_row else expected["point_id"])
                ),
                "stationCode": station_code,
                "stationDisplayName": station_display.get("stationDisplayName"),
                "scopeDisplayName": station_display.get("scopeDisplayName", station_code),
                "pointRole": point_row["point_role"] if point_row else "PRIMARY",
                "histTable": point_row["hist_table"] if point_row else "his_data",
                "histField": point_row["hist_field"] if point_row else None,
                "rtPointId": point_row["rt_point_id"] if point_row else None,
                "convertExpr": "IDENTITY",
                "mappingStatus": "待注册",
            }
        )
    return fallback


def derived_binding_rows(
    conn: duckdb.DuckDBPyConnection,
    point_map: dict[str, dict[str, Any]] | None = None,
    station_map: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    point_map = point_map or {}
    station_map = station_map or {}
    rows = fetch_rows(
        conn,
        """
        SELECT
          binding_id,
          scope_type,
          scope_key,
          binding_kind,
          source_indicator_code,
          source_scope_type,
          source_scope_key,
          point_id,
          point_role,
          source_unit,
          canonical_unit,
          convert_expr,
          mapping_status
        FROM cfg_indicator_binding
        WHERE indicator_code = ?
        ORDER BY binding_priority, scope_key, binding_id
        """,
        (DERIVED_INDICATOR_CODE,),
    )
    return [
        {
            "bindingId": row["binding_id"],
            "scopeType": row["scope_type"],
            "scopeKey": row["scope_key"],
            "bindingKind": row["binding_kind"],
            "sourceIndicatorCode": row["source_indicator_code"],
            "sourceScopeType": row["source_scope_type"],
            "sourceScopeKey": row["source_scope_key"],
            "pointId": row["point_id"],
            "pointDisplayName": point_map.get(row["point_id"], {}).get("pointDisplayName") if row["point_id"] else None,
            "pointUniqueId": point_map.get(row["point_id"], {}).get("pointUniqueId") if row["point_id"] else None,
            "pointLabel": (
                point_map.get(row["point_id"], {}).get("pointLabel")
                if row["point_id"]
                else "三场站汇总"
            ),
            "stationCode": row["scope_key"] if row["scope_type"] == "station" else None,
            "stationDisplayName": station_map.get(row["scope_key"], {}).get("stationDisplayName")
            if row["scope_type"] == "station"
            else "楼王+大有+海翔",
            "scopeDisplayName": station_map.get(row["scope_key"], {}).get("scopeDisplayName")
            if row["scope_type"] == "station"
            else "三场站汇总",
            "pointRole": row["point_role"],
            "histTable": None,
            "histField": None,
            "rtPointId": None,
            "convertExpr": row["convert_expr"],
            "mappingStatus": row["mapping_status"],
            "sourceUnit": row["source_unit"],
            "canonicalUnit": row["canonical_unit"],
        }
        for row in rows
    ]


def raw_stats(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    rows = fetch_rows(
        conn,
        """
        SELECT
          COUNT(*) AS row_count,
          COUNT(DISTINCT point_id) AS point_count,
          MIN(ts) AS min_ts,
          MAX(ts) AS max_ts,
          MAX(batch_id) AS latest_batch,
          MIN(unit) AS raw_unit,
          COUNT(DISTINCT unit) AS unit_count
        FROM ts_raw_value
        WHERE indicator_code = ?
        """,
        (INDICATOR_CODE,),
    )
    return rows[0] if rows else {
        "row_count": 0,
        "point_count": 0,
        "min_ts": None,
        "max_ts": None,
        "latest_batch": None,
        "raw_unit": None,
        "unit_count": 0,
    }


def latest_batch_results_for(
    conn: duckdb.DuckDBPyConnection,
    indicator_code: str,
    batch_id: str | None,
    station_map: dict[str, dict[str, Any]] | None = None,
    *,
    limit: int = 60,
) -> list[dict[str, Any]]:
    if not batch_id:
        return []
    station_map = station_map or {}
    rows = fetch_rows(
        conn,
        """
        SELECT result_id, station_code, scope_key, ts, value, unit, result_status, quality_summary, batch_id
        FROM ts_indicator_result
        WHERE indicator_code = ?
          AND batch_id = ?
        ORDER BY ts DESC, station_code, result_id
        LIMIT ?
        """,
        (indicator_code, batch_id, limit),
    )
    return [
        {
            "resultId": row["result_id"],
            "stationCode": row["station_code"],
            "stationDisplayName": station_map.get(row["station_code"], {}).get("stationDisplayName"),
            "scopeKey": row["scope_key"],
            "scopeDisplayName": station_map.get(row["station_code"], {}).get("scopeDisplayName", row["scope_key"]),
            "ts": row["ts"],
            "value": row["value"],
            "unit": row["unit"],
            "resultStatus": row["result_status"],
            "qualitySummary": row["quality_summary"],
            "batchId": row["batch_id"],
        }
        for row in rows
    ]


def latest_batch_results(
    conn: duckdb.DuckDBPyConnection,
    batch_id: str | None,
    station_map: dict[str, dict[str, Any]] | None = None,
    *,
    limit: int = 60,
) -> list[dict[str, Any]]:
    return latest_batch_results_for(conn, INDICATOR_CODE, batch_id, station_map, limit=limit)


def all_result_rows_for(
    conn: duckdb.DuckDBPyConnection,
    indicator_code: str,
    station_map: dict[str, dict[str, Any]] | None = None,
    *,
    limit: int = 120,
) -> list[dict[str, Any]]:
    station_map = station_map or {}
    rows = fetch_rows(
        conn,
        """
        SELECT result_id, station_code, scope_key, ts, value, unit, result_status, quality_summary, batch_id
        FROM ts_indicator_result
        WHERE indicator_code = ?
        ORDER BY ts DESC, batch_id DESC, station_code
        LIMIT ?
        """,
        (indicator_code, limit),
    )
    return [
        {
            "resultId": row["result_id"],
            "stationCode": row["station_code"],
            "stationDisplayName": station_map.get(row["station_code"], {}).get("stationDisplayName"),
            "scopeKey": row["scope_key"],
            "scopeDisplayName": station_map.get(row["station_code"], {}).get("scopeDisplayName", row["scope_key"]),
            "ts": row["ts"],
            "value": row["value"],
            "unit": row["unit"],
            "resultStatus": row["result_status"],
            "qualitySummary": row["quality_summary"],
            "batchId": row["batch_id"],
        }
        for row in rows
    ]


def all_result_rows(
    conn: duckdb.DuckDBPyConnection,
    station_map: dict[str, dict[str, Any]] | None = None,
    *,
    limit: int = 120,
) -> list[dict[str, Any]]:
    return all_result_rows_for(conn, INDICATOR_CODE, station_map, limit=limit)


def result_stats_for(conn: duckdb.DuckDBPyConnection, indicator_code: str) -> dict[str, Any]:
    rows = fetch_rows(
        conn,
        """
        SELECT
          COUNT(*) AS result_count,
          COUNT(DISTINCT batch_id) AS batch_count,
          COUNT(DISTINCT station_code) AS station_count,
          MIN(ts) AS min_ts,
          MAX(ts) AS max_ts,
          MIN(unit) AS unit
        FROM ts_indicator_result
        WHERE indicator_code = ?
        """,
        (indicator_code,),
    )
    return rows[0] if rows else {
        "result_count": 0,
        "batch_count": 0,
        "station_count": 0,
        "min_ts": None,
        "max_ts": None,
        "unit": None,
    }


def result_stats(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    return result_stats_for(conn, INDICATOR_CODE)


def latest_batch_summary_for(
    conn: duckdb.DuckDBPyConnection,
    indicator_code: str,
    batch_id: str | None,
) -> dict[str, Any] | None:
    if not batch_id:
        return None
    rows = fetch_rows(
        conn,
        """
        SELECT
          COUNT(*) AS result_count,
          COUNT(DISTINCT station_code) AS station_count,
          MIN(ts) AS min_ts,
          MAX(ts) AS max_ts,
          MIN(unit) AS unit,
          MIN(result_status) AS result_status
        FROM ts_indicator_result
        WHERE indicator_code = ?
          AND batch_id = ?
        """,
        (indicator_code, batch_id),
    )
    if not rows:
        return None
    row = rows[0]
    row["batch_id"] = batch_id
    row["lineage_count"] = safe_divisor(
        fetch_one(
            conn,
            """
            SELECT COUNT(*)
            FROM ts_indicator_lineage l
            JOIN ts_indicator_result r
              ON r.result_id = l.result_id
            WHERE r.indicator_code = ?
              AND r.batch_id = ?
            """,
            (indicator_code, batch_id),
        )
    )
    row["unit"] = mixed_unit_label(conn, indicator_code, batch_id)
    return row


def latest_batch_summary(conn: duckdb.DuckDBPyConnection, batch_id: str | None) -> dict[str, Any] | None:
    return latest_batch_summary_for(conn, INDICATOR_CODE, batch_id)


def lineage_rows(
    conn: duckdb.DuckDBPyConnection,
    batch_id: str | None,
    point_map: dict[str, dict[str, Any]] | None = None,
    station_map: dict[str, dict[str, Any]] | None = None,
    *,
    limit: int = 100,
) -> list[dict[str, Any]]:
    if not batch_id:
        return []
    point_map = point_map or {}
    station_map = station_map or {}
    rows = fetch_rows(
        conn,
        """
        SELECT
          l.lineage_id,
          l.result_id,
          l.source_batch_id,
          l.source_point_id,
          l.source_ts,
          l.source_value,
          l.source_unit,
          l.normalized_value,
          l.role,
          l.applied_formula_fragment,
          r.station_code,
          r.ts AS result_ts,
          r.value AS result_value
        FROM ts_indicator_lineage l
        JOIN ts_indicator_result r
          ON r.result_id = l.result_id
        WHERE r.indicator_code = ?
          AND r.batch_id = ?
        ORDER BY l.source_ts DESC, l.lineage_id
        LIMIT ?
        """,
        (INDICATOR_CODE, batch_id, limit),
    )
    return [
        {
            "lineageId": row["lineage_id"],
            "resultId": row["result_id"],
            "stationCode": row["station_code"],
            "stationDisplayName": station_map.get(row["station_code"], {}).get("stationDisplayName"),
            "sourceBatchId": row["source_batch_id"],
            "sourcePointId": row["source_point_id"],
            "sourcePointDisplayName": point_map.get(row["source_point_id"], {}).get("pointDisplayName"),
            "sourcePointUniqueId": point_map.get(row["source_point_id"], {}).get("pointUniqueId"),
            "sourcePointLabel": point_map.get(row["source_point_id"], {}).get("pointLabel", row["source_point_id"]),
            "sourceTs": row["source_ts"],
            "sourceValue": row["source_value"],
            "sourceUnit": row["source_unit"],
            "normalizedValue": row["normalized_value"],
            "role": row["role"],
            "appliedFormulaFragment": row["applied_formula_fragment"],
            "resultTs": row["result_ts"],
            "resultValue": row["result_value"],
        }
        for row in rows
    ]


def flow_nodes(conn: duckdb.DuckDBPyConnection, bindings: list[dict[str, Any]], latest_batch: dict[str, Any] | None) -> list[dict[str, Any]]:
    indicator = latest_indicator_row(conn)
    formula_count = safe_divisor(
        fetch_one(conn, "SELECT COUNT(*) FROM cfg_indicator_formula_version WHERE indicator_code = ?", (INDICATOR_CODE,))
    )
    result_count = safe_divisor(
        fetch_one(conn, "SELECT COUNT(*) FROM ts_indicator_result WHERE indicator_code = ?", (INDICATOR_CODE,))
    )
    lineage_count = safe_divisor(
        fetch_one(
            conn,
            "SELECT COUNT(*) FROM ts_indicator_lineage l JOIN ts_indicator_result r ON r.result_id = l.result_id WHERE r.indicator_code = ?",
            (INDICATOR_CODE,),
        )
    )
    raw = raw_stats(conn)
    execution_count = safe_divisor(
        fetch_one(conn, "SELECT COUNT(*) FROM log_batch WHERE batch_type = 'INDICATOR_TASK' AND indicator_codes LIKE ?", (f"%{INDICATOR_CODE}%",))
    )
    nodes = [
        {
            "id": "indicator",
            "label": "指标定义",
            "status": "ready" if indicator else "empty",
            "count": 1 if indicator else 0,
            "summary": indicator["indicator_name"] if indicator else "尚未从运行表读取到指标注册信息",
            "meta": {
                "indicatorCode": INDICATOR_CODE,
                "indicatorName": indicator["indicator_name"] if indicator else "交易有功功率",
                "status": indicator["status"] if indicator else "ACTIVE",
                "versionNo": indicator["version_no"] if indicator else "v1",
            },
        },
        {
            "id": "formula",
            "label": "公式版本",
            "status": "ready" if formula_count else "empty",
            "count": formula_count,
            "summary": indicator["formula_desc"] if indicator else "COMPUTED = IDENTITY(PRIMARY)",
            "meta": {
                "calcMode": indicator["calc_mode"] if indicator else "DIRECT",
                "formulaDesc": indicator["formula_desc"] if indicator else "COMPUTED = IDENTITY(PRIMARY)",
                "formulaVersionCount": formula_count,
            },
        },
        {
            "id": "binding",
            "label": "绑定测点",
            "status": "ready" if bindings else "empty",
            "count": len(bindings),
            "summary": f"覆盖 {len({row['scopeKey'] for row in bindings})} 个 pilot 场站",
            "meta": {"bindings": bindings},
        },
        {
            "id": "raw",
            "label": "历史原始值",
            "status": "ready" if safe_divisor(raw["row_count"]) else "empty",
            "count": safe_divisor(raw["row_count"]),
            "summary": f"{safe_divisor(raw['point_count'])} 个测点，时间范围 {raw['min_ts'] or '-'} → {raw['max_ts'] or '-'}",
            "meta": {
                **raw,
                "rawUnitLabel": raw.get("raw_unit"),
                "rawUnitCount": safe_divisor(raw.get("unit_count")),
            },
        },
        {
            "id": "batch",
            "label": "执行批次",
            "status": "ready" if latest_batch else "empty",
            "count": execution_count,
            "summary": latest_batch["batchId"] if latest_batch else "尚未运行指标样例批次",
            "meta": latest_batch or {},
        },
        {
            "id": "result",
            "label": "结果与血缘",
            "status": "ready" if result_count or lineage_count else "empty",
            "count": result_count,
            "summary": f"结果 {result_count} 条 / 血缘 {lineage_count} 条",
            "meta": {
                "resultCount": result_count,
                "lineageCount": lineage_count,
            },
        },
    ]
    return nodes


def lineage_graph(bindings: list[dict[str, Any]], latest_batch: dict[str, Any] | None, latest_summary: dict[str, Any] | None) -> dict[str, Any]:
    nodes: list[dict[str, Any]] = [
        {
            "id": "node-indicator",
            "label": "TRD-001",
            "type": "indicator",
            "status": "ready",
            "meta": {
                "indicatorCode": INDICATOR_CODE,
                "indicatorName": "交易有功功率",
            },
        },
        {
            "id": "node-formula",
            "label": "IDENTITY(PRIMARY)",
            "type": "formula",
            "status": "ready",
            "meta": {
                "calcMode": "DIRECT",
            },
        },
    ]
    edges = [
        {"source": "node-indicator", "target": "node-formula", "label": "应用公式"},
    ]

    for binding in bindings:
        binding_node_id = f"binding-{binding['bindingId']}"
        point_node_id = f"point-{binding['pointId']}"
        nodes.append(
            {
                "id": binding_node_id,
                "label": binding.get("scopeDisplayName") or binding["scopeKey"],
                "type": "binding",
                "status": "ready" if binding["mappingStatus"] != "待注册" else "empty",
                "meta": binding,
            }
        )
        nodes.append(
            {
                "id": point_node_id,
                "label": binding.get("pointLabel") or binding["pointId"],
                "type": "point",
                "status": "ready",
                "meta": binding,
            }
        )
        edges.append({"source": "node-formula", "target": binding_node_id, "label": "绑定"})
        edges.append({"source": binding_node_id, "target": point_node_id, "label": binding["histField"] or "原始点位"})

    if latest_batch:
        batch_node_id = f"batch-{latest_batch['batchId']}"
        nodes.append(
            {
                "id": batch_node_id,
                "label": latest_batch["batchId"],
                "type": "batch",
                "status": "ready" if latest_batch["status"] == "SUCCESS" else "error",
                "meta": latest_batch,
            }
        )
        result_node_id = f"result-{latest_batch['batchId']}"
        nodes.append(
            {
                "id": result_node_id,
                "label": f"结果 {latest_summary['result_count'] if latest_summary else 0} 条",
                "type": "result",
                "status": "ready" if latest_summary and safe_divisor(latest_summary["result_count"]) else "empty",
                "meta": latest_summary or {},
            }
        )
        for binding in bindings:
            edges.append(
                {
                    "source": f"point-{binding['pointId']}",
                    "target": batch_node_id,
                    "label": "参与批次",
                }
            )
        edges.append({"source": batch_node_id, "target": result_node_id, "label": "写入结果/血缘"})

    grouped_nodes: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for node in nodes:
        grouped_nodes[node["type"]].append(node)

    columns = [
        {
            "id": "indicator-column",
            "title": "指标与公式",
            "nodes": grouped_nodes.get("indicator", []) + grouped_nodes.get("formula", []),
        },
        {
            "id": "binding-column",
            "title": "绑定层",
            "nodes": grouped_nodes.get("binding", []),
        },
        {
            "id": "point-column",
            "title": "源测点层",
            "nodes": grouped_nodes.get("point", []),
        },
        {
            "id": "result-column",
            "title": "批次与结果",
            "nodes": grouped_nodes.get("batch", []) + grouped_nodes.get("result", []),
        },
    ]
    return {"columns": columns, "edges": edges, "nodes": nodes}


def detail_payload(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    excel = load_indicator_excel()
    indicator = latest_indicator_row(conn)
    point_map, station_map = build_point_display_maps(conn)
    bindings = binding_rows(conn, point_map, station_map)
    source_field_examples = bound_source_field_examples(bindings)
    latest_success = latest_execution_batch(conn, success_only=True)
    latest_batch = latest_execution_batch(conn, success_only=False)
    latest_summary = latest_batch_summary(conn, latest_success["batchId"] if latest_success else None)
    records = execution_records(conn)
    result_snapshot = result_stats(conn)
    flow = flow_nodes(conn, bindings, latest_batch)
    graph = lineage_graph(bindings, latest_success, latest_summary)

    basic_info = {
        "indicatorCode": INDICATOR_CODE,
        "indicatorName": (indicator or {}).get("indicator_name") or excel["basicInfo"].get("指标名称") or "交易有功功率",
        "businessDomain": excel["basicInfo"].get("业务领域") or (indicator or {}).get("business_domain"),
        "definition": excel["basicInfo"].get("指标定义"),
        "scope": excel["basicInfo"].get("统计范围"),
        "formula": excel["basicInfo"].get("计算公式") or (indicator or {}).get("formula_desc"),
        "timeGranularity": excel["basicInfo"].get("时间粒度") or (indicator or {}).get("time_granularity"),
        "unit": (indicator or {}).get("unit") or excel["basicInfo"].get("单位"),
        "sourceSystem": excel["basicInfo"].get("来源系统") or (indicator or {}).get("source_system"),
        "updateFrequency": excel["basicInfo"].get("更新频率") or (indicator or {}).get("sample_freq"),
        "owner": excel["basicInfo"].get("负责人") or (indicator or {}).get("owner"),
        "status": excel["basicInfo"].get("状态") or (indicator or {}).get("status"),
        "effectiveDate": excel["basicInfo"].get("生效日期") or (indicator or {}).get("effective_from"),
        "versionNo": (indicator or {}).get("version_no"),
        "calcMode": (indicator or {}).get("calc_mode"),
        "qualityGatePolicy": (indicator or {}).get("quality_gate_policy"),
    }

    page_stats = {
        "indicatorCount": len(SUPPORTED_INDICATOR_CODES),
        "bindingCount": len(bindings),
        "rawValueCount": safe_divisor(raw_stats(conn)["row_count"]),
        "executionCount": len(records),
        "resultCount": safe_divisor(result_snapshot["result_count"]),
        "lineageCount": safe_divisor(
            fetch_one(
                conn,
                "SELECT COUNT(*) FROM ts_indicator_lineage l JOIN ts_indicator_result r ON r.result_id = l.result_id WHERE r.indicator_code = ?",
                (INDICATOR_CODE,),
            )
        ),
        "latestBatch": latest_batch["batchId"] if latest_batch else None,
        "latestBatchStatus": latest_batch["status"] if latest_batch else None,
    }

    return {
        "pageStats": page_stats,
        "basicInfo": basic_info,
        "sourceTrace": {
            "sourceSheet": excel["sourceTrace"].get("来源Sheet") if excel["sourceTrace"] else None,
            "sourceIndicatorName": excel["sourceTrace"].get("来源指标名称") if excel["sourceTrace"] else None,
            "samplePeriod": excel["sourceTrace"].get("采样周期样例") if excel["sourceTrace"] else None,
            "sourceFieldExample": "；".join(source_field_examples) if source_field_examples else None,
            "sourceRecordCount": len(source_field_examples) if source_field_examples else None,
        },
        "boundSourceFieldExamples": source_field_examples,
        "dimensionGroups": excel["dimensionGroups"],
        "bindingRows": bindings,
        "flowNodes": flow,
        "executionRecords": records,
        "latestBatchSummary": latest_summary,
        "latestBatchResults": latest_batch_results(
            conn,
            latest_success["batchId"] if latest_success else None,
            station_map,
        ),
        "allResultRows": all_result_rows(conn, station_map),
        "allResultStats": {
            "resultCount": safe_divisor(result_snapshot["result_count"]),
            "batchCount": safe_divisor(result_snapshot["batch_count"]),
            "stationCount": safe_divisor(result_snapshot["station_count"]),
            "minTs": result_snapshot["min_ts"],
            "maxTs": result_snapshot["max_ts"],
            "unit": result_snapshot["unit"],
        },
        "lineageGraph": graph,
        "lineageRows": lineage_rows(conn, latest_success["batchId"] if latest_success else None, point_map, station_map),
        "latestSuccessBatch": latest_success,
        "latestExecutionBatch": latest_batch,
        "emptyStateReason": None if latest_success else "尚未执行样例批次",
    }


def derived_detail_payload(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    point_map, station_map = build_point_display_maps(conn)
    indicator = latest_indicator_row_for(conn, DERIVED_INDICATOR_CODE)
    latest_success = latest_execution_batch_for(conn, DERIVED_INDICATOR_CODE, success_only=True)
    latest_batch = latest_execution_batch_for(conn, DERIVED_INDICATOR_CODE, success_only=False)
    records = execution_records_for(conn, DERIVED_INDICATOR_CODE)
    bindings = derived_binding_rows(conn, point_map, station_map)
    source_field_bindings = [item for item in bindings if item.get("scopeType") == "station"]
    result_snapshot = result_stats_for(conn, DERIVED_INDICATOR_CODE)
    latest_summary = latest_batch_summary_for(conn, DERIVED_INDICATOR_CODE, latest_success["batchId"] if latest_success else None)
    station_results = derived_station_results(conn, latest_success["batchId"] if latest_success else None, station_map)
    total_result = derived_total_result(conn, latest_success["batchId"] if latest_success else None)
    lineage_samples = derived_lineage_samples(conn, latest_success["batchId"] if latest_success else None, station_map)
    source_field_examples = [
        f"{item['sourceHistTable']}.{item['sourceHistField']}"
        for item in lineage_samples
        if item.get("sourceHistTable") and item.get("sourceHistField")
    ]

    return {
        "pageStats": {
            "indicatorCount": 2,
            "bindingCount": len(bindings),
            "rawValueCount": 0,
            "executionCount": len(records),
            "resultCount": safe_divisor(result_snapshot["result_count"]),
            "lineageCount": safe_divisor(
                fetch_one(
                    conn,
                    "SELECT COUNT(*) FROM ts_indicator_lineage l JOIN ts_indicator_result r ON r.result_id = l.result_id WHERE r.indicator_code = ?",
                    (DERIVED_INDICATOR_CODE,),
                )
            ),
            "latestBatch": latest_batch["batchId"] if latest_batch else None,
            "latestBatchStatus": latest_batch["status"] if latest_batch else None,
        },
        "basicInfo": {
            "indicatorCode": DERIVED_INDICATOR_CODE,
            "indicatorName": (indicator or {}).get("indicator_name") or "交易有功功率（1小时汇总）",
            "businessDomain": (indicator or {}).get("business_domain"),
            "definition": "固定 2024-12-09 12:00:00–13:00:00 窗口，先按场站对 TRD-001 5 分钟结果取均值，再对三场站求和。",
            "scope": "楼王 / 大有 / 海翔 + 三场站总和",
            "formula": (indicator or {}).get("formula_desc"),
            "timeGranularity": (indicator or {}).get("time_granularity"),
            "unit": "场站结果 kW；总结果 MW",
            "sourceSystem": (indicator or {}).get("source_system"),
            "updateFrequency": (indicator or {}).get("sample_freq"),
            "owner": (indicator or {}).get("owner"),
            "status": (indicator or {}).get("status"),
            "effectiveDate": (indicator or {}).get("effective_from"),
            "versionNo": (indicator or {}).get("version_no"),
            "calcMode": (indicator or {}).get("calc_mode"),
            "qualityGatePolicy": (indicator or {}).get("quality_gate_policy"),
        },
        "sourceTrace": {
            "sourceSheet": None,
            "sourceIndicatorName": "JS-DG-TRD-001",
            "samplePeriod": derived_window_payload()["label"],
            "sourceFieldExample": "来自 JS-DG-TRD-001 的 5 分钟结果",
            "sourceRecordCount": len(source_field_examples),
        },
        "boundSourceFieldExamples": sorted(set(source_field_examples)),
        "dimensionGroups": [
            {"dimensionName": "组织维度", "valueCount": 3, "previewValues": ["大有", "海翔", "楼王"]},
            {"dimensionName": "时间维度", "valueCount": 1, "previewValues": [derived_window_payload()["label"]]},
        ],
        "bindingRows": bindings,
        "flowNodes": [
            {
                "id": "indicator",
                "label": "指标定义",
                "status": "ready",
                "count": 1,
                "summary": "派生自 TRD-001 的 1 小时样例指标",
                "meta": {
                    "indicatorCode": DERIVED_INDICATOR_CODE,
                    "indicatorName": (indicator or {}).get("indicator_name") or "交易有功功率（1小时汇总）",
                    "windowLabel": derived_window_payload()["label"],
                },
            },
            {
                "id": "binding",
                "label": "组织绑定",
                "status": "ready" if bindings else "empty",
                "count": len(bindings),
                "summary": "3 个场站结果 + 1 个总和结果",
                "meta": {"bindings": bindings},
            },
            {
                "id": "raw",
                "label": "上游5分钟结果",
                "status": "ready" if latest_success else "empty",
                "count": 36,
                "summary": "从 TRD-001 读取 3 个场站各 12 条 5 分钟结果",
                "meta": {
                    "point_count": 3,
                    "min_ts": derived_window_payload()["windowStart"],
                    "max_ts": derived_window_payload()["windowEnd"],
                    "rawUnitLabel": "kW",
                    "latest_batch": latest_success["batchId"] if latest_success else None,
                },
            },
            {
                "id": "batch",
                "label": "执行批次",
                "status": "ready" if latest_batch else "empty",
                "count": len(records),
                "summary": latest_batch["batchId"] if latest_batch else "尚未运行 1 小时派生批次",
                "meta": latest_batch or {},
            },
            {
                "id": "result",
                "label": "小时结果",
                "status": "ready" if latest_summary else "empty",
                "count": safe_divisor(result_snapshot["result_count"]),
                "summary": f"站级结果 {len(station_results)} 条 / 总结果 {1 if total_result else 0} 条",
                "meta": {
                    "resultCount": safe_divisor(result_snapshot["result_count"]),
                    "lineageCount": safe_divisor(result_snapshot["result_count"]) and len(lineage_samples),
                },
            },
        ],
        "executionRecords": records,
        "latestBatchSummary": latest_summary,
        "latestBatchResults": latest_batch_results_for(
            conn,
            DERIVED_INDICATOR_CODE,
            latest_success["batchId"] if latest_success else None,
            station_map,
        ),
        "allResultRows": all_result_rows_for(conn, DERIVED_INDICATOR_CODE, station_map),
        "allResultStats": {
            "resultCount": safe_divisor(result_snapshot["result_count"]),
            "batchCount": safe_divisor(result_snapshot["batch_count"]),
            "stationCount": safe_divisor(result_snapshot["station_count"]),
            "minTs": result_snapshot["min_ts"],
            "maxTs": result_snapshot["max_ts"],
            "unit": mixed_unit_label(conn, DERIVED_INDICATOR_CODE),
        },
        "lineageGraph": {"columns": [], "edges": [], "nodes": []},
        "lineageRows": lineage_samples,
        "latestSuccessBatch": latest_success,
        "latestExecutionBatch": latest_batch,
        "emptyStateReason": None if latest_success else "尚未执行 1 小时样例批次",
        "viewMode": "derived_h1",
        "windowInfo": derived_window_payload(),
        "stationHourlyResults": station_results,
        "totalHourlyResult": total_result,
        "lineageView": {
            "summary": {
                "latestBatchId": latest_success["batchId"] if latest_success else None,
                "resultCount": safe_divisor(result_snapshot["result_count"]),
                "lineageCount": len(lineage_samples),
                "sourceFieldCount": len(source_field_bindings),
                "sourceRowCount": 36,
            },
            "steps": [
                {"id": "upstream", "label": "TRD-001 5分钟结果", "summary": "每站 12 条、共 36 条 kW 结果"},
                {"id": "station_avg", "label": "1小时场站均值", "summary": "按场站分别取 1 小时平均值，产出 3 条 kW 结果"},
                {"id": "station_sum", "label": "三站求和", "summary": "对 3 条场站小时结果求和"},
                {"id": "unit_convert", "label": "kW 转 MW", "summary": "总结果在求和后除以 1000"},
                {"id": "result_batch", "label": "结果批次", "summary": latest_success["batchId"] if latest_success else "尚未生成"},
            ],
            "sourceFields": source_field_bindings,
            "sampleRows": lineage_samples,
        },
    }


def execution_detail_payload_for(conn: duckdb.DuckDBPyConnection, indicator_code: str, batch_id: str) -> dict[str, Any]:
    point_map, station_map = build_point_display_maps(conn)
    record = execution_record_for(conn, indicator_code, batch_id)
    if not record:
        return {
            "__error__": {
                "statusCode": 404,
                "message": f"找不到批次 {batch_id}。",
                "detail": f"请确认该批次属于 {indicator_code} 指标执行记录。",
            }
        }

    stored = stored_batch_result_for(conn, indicator_code, batch_id)
    result_batch_id = None
    if stored and stored["resultBatchId"]:
        result_batch_id = stored["resultBatchId"]
    elif record["status"] == "SUCCESS":
        result_batch_id = batch_id

    summary = latest_batch_summary_for(conn, indicator_code, result_batch_id)
    return {
        "executionRecord": record,
        "storedResult": stored
        or {
            "batchId": batch_id,
            "indicatorCode": indicator_code,
            "taskName": record["taskLabel"] or ("task:demo_h1" if indicator_code == DERIVED_INDICATOR_CODE else "task:demo"),
            "status": record["status"],
            "resultBatchId": result_batch_id,
            "resultRowCount": safe_divisor(summary["result_count"]) if summary else 0,
            "resultStationCount": safe_divisor(summary["station_count"]) if summary else 0,
            "lineageRowCount": safe_divisor(summary["lineage_count"]) if summary else 0,
            "resultMinTs": summary["min_ts"] if summary else None,
            "resultMaxTs": summary["max_ts"] if summary else None,
            "resultUnit": summary["unit"] if summary else None,
            "resultStatusSummary": summary["result_status"] if summary else None,
            "stepResults": {},
            "acceptance": [],
            "reportPath": None,
            "acceptanceReportPath": None,
        },
        "batchSummary": summary,
        "batchResults": latest_batch_results_for(conn, indicator_code, result_batch_id, station_map, limit=120),
        "batchLineageSamples": (
            derived_lineage_samples(conn, result_batch_id, station_map, limit=120)
            if indicator_code == DERIVED_INDICATOR_CODE
            else lineage_rows(conn, result_batch_id, point_map, station_map, limit=120)
        ),
    }


def execution_detail_payload(conn: duckdb.DuckDBPyConnection, batch_id: str) -> dict[str, Any]:
    return execution_detail_payload_for(conn, INDICATOR_CODE, batch_id)


def overview_payload(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    items = list_items(conn)
    latest_batches = [
        batch
        for batch in (
            latest_execution_batch_for(conn, INDICATOR_CODE, success_only=False),
            latest_execution_batch_for(conn, DERIVED_INDICATOR_CODE, success_only=False),
        )
        if batch
    ]
    latest_batch = max(latest_batches, key=lambda item: item["startedAt"] or "") if latest_batches else None
    return {
        "pageStats": {
            "indicatorCount": len(items),
            "readyCount": sum(1 for item in items if item["displayStatus"] == "已产出结果"),
            "resultCount": sum(item["resultCount"] for item in items),
            "lineageCount": sum(item["lineageCount"] for item in items),
            "latestBatch": latest_batch,
        },
        "items": items,
    }


def run_demo(indicator_code: str) -> dict[str, Any]:
    task_name = "demo_h1" if indicator_code == DERIVED_INDICATOR_CODE else "demo"
    conn = connect_db(read_only=False)
    try:
        result = execute_task(
            conn,
            task_name=task_name,
            steps=["register", "compute", "verify"] if task_name == "demo_h1" else ["register", "load_sample_raw", "compute", "verify"],
            db_path=DB_PATH,
            output_dir=OUTPUT_DIR,
            source_file=DEFAULT_SOURCE_FILE,
        )
        report_path = OUTPUT_DIR / f"indicator_batch_report__{task_name}.md"
        acceptance_path = OUTPUT_DIR / f"indicator_acceptance_report__{indicator_code.lower().replace('-', '_')}.md"
        return {
            "ok": True,
            "batchId": result["batch_id"],
            "status": result["status"],
            "stepResults": result["step_results"],
            "acceptance": result["acceptance"],
            "reportPath": result["report_path"] or str(report_path),
            "acceptanceReportPath": result["acceptance_report_path"]
            or (str(acceptance_path) if acceptance_path.exists() else None),
        }
    except IndicatorBatchError as exc:
        return {
            "__error__": {
                "statusCode": 500,
                "message": exc.message,
                "detail": exc.fix,
            }
        }
    finally:
        conn.close()


def resolve_payload(action: str, args: dict[str, Any]) -> dict[str, Any]:
    indicator_code = args.get("indicatorCode", INDICATOR_CODE)
    if indicator_code not in SUPPORTED_INDICATOR_CODES:
        return {
            "__error__": {
                "statusCode": 404,
                "message": f"当前 demo 只支持 {', '.join(SUPPORTED_INDICATOR_CODES)}。",
                "detail": f"收到的 indicatorCode={indicator_code}",
            }
        }

    if action == "demo-run":
        return run_demo(indicator_code)

    conn = connect_db(read_only=True)
    try:
        if action == "overview":
            return overview_payload(conn)
        if action == "detail":
            return derived_detail_payload(conn) if indicator_code == DERIVED_INDICATOR_CODE else detail_payload(conn)
        if action == "execution-detail":
            batch_id = args.get("batchId")
            if not batch_id:
                return {
                    "__error__": {
                        "statusCode": 400,
                        "message": "缺少 batchId。",
                        "detail": "调用 execution-detail 时必须传入 batchId。",
                    }
                }
            return execution_detail_payload_for(conn, indicator_code, batch_id)
        return {
            "__error__": {
                "statusCode": 400,
                "message": f"unknown action: {action}",
                "detail": "可用动作: overview/detail/execution-detail/demo-run",
            }
        }
    finally:
        conn.close()


def api_response(action: str, args: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    args = args or {}
    try:
        payload = resolve_payload(action, args)
    except Exception as exc:
        return 500, {"message": "Failed to read indicator data from DuckDB.", "detail": str(exc)}

    error = payload.get("__error__")
    if error:
        return error.get("statusCode", 500), {
            "message": error.get("message", "Indicator API request failed."),
            "detail": error.get("detail", ""),
        }
    return 200, payload


def main() -> None:
    action = sys.argv[1] if len(sys.argv) > 1 else "overview"
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    dump_json(resolve_payload(action, args), sys.stdout)


if __name__ == "__main__":
    main()
