#!/usr/bin/env python3
from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import duckdb

TOOLS_ROOT = Path(__file__).resolve().parent
if str(TOOLS_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOLS_ROOT))

try:
    from .json_safe import dump_json
except ImportError:  # pragma: no cover - script entrypoint
    from json_safe import dump_json
from point_display import (
    enrich_point_display,
    load_station_display_map,
    point_sample_columns,
    point_sample_config,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "data" / "db" / "local.duckdb"
INDICATOR_CODE = "JS-DG-TRD-001"


@dataclass(frozen=True)
class PointTypeConfig:
    key: str
    label: str
    summary: str
    status_note: str
    order_no: int


POINT_TYPE_CONFIGS = [
    PointTypeConfig("YC", "遥测", "TRD-001 相关的遥测测点", "当前 TRD-001 未接入遥测以外点位", 1),
    PointTypeConfig("YX", "遥信", "TRD-001 相关的遥信测点", "当前 TRD-001 未接入该类点位", 2),
    PointTypeConfig("YK", "遥控", "TRD-001 相关的遥控测点", "当前 TRD-001 未接入该类点位", 3),
    PointTypeConfig("YM", "遥脉", "TRD-001 相关的遥脉测点", "当前 TRD-001 未接入该类点位", 4),
]

POINT_TYPE_LOOKUP = {item.key: item for item in POINT_TYPE_CONFIGS}

OBJECT_TYPE_LABELS = {
    "S": "场站",
    "E": "设备",
    "U": "组织单元",
}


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


def point_type_label(point_type: str | None) -> str:
    if not point_type:
        return "-"
    return POINT_TYPE_LOOKUP.get(point_type, PointTypeConfig(point_type, point_type, "", "", 999)).label


def point_record_to_summary(row: dict[str, Any]) -> dict[str, Any]:
    display_name = row.get("display_name")
    unique_identifier = row.get("unique_identifier")
    return {
        "pointId": row["point_id"],
        "displayName": display_name,
        "listName": display_name or unique_identifier or row["point_id"],
        "samplePointId": unique_identifier,
        "sampleIdLabel": "历史采样保存域名",
        "sampleMatched": bool(row.get("sample_matched")),
        "stationDisplayName": row.get("station_display_name"),
        "dispatchDisplayName": row.get("dispatch_display_name"),
        "tradingDisplayName": row.get("trading_display_name"),
        "pointType": row["point_type"],
        "pointTypeLabel": point_type_label(row["point_type"]),
        "indicatorCode": row["indicator_code"],
        "pointRole": row["point_role"],
        "mappingStatus": row["mapping_status"],
        "stationCode": row["station_code"],
        "pointNameStd": row["point_name_std"],
        "rawName": row["point_name_raw"],
        "mdEntityType": row["md_entity_type"],
        "mdCode": row["md_code"],
        "histTable": row["hist_table"],
        "histField": row["hist_field"],
        "rtPointId": row["rt_point_id"],
        "sourceSystem": row["source_system"],
        "unit": row["unit"],
        "sampleFreq": row["sample_freq"],
        "deviceName": row["device_name"],
        "signalName": row["signal_name"],
        "rdfId": row["rdf_id"],
        "localPointNo": row["local_point_no"],
        "bayName": row["bay_name"],
        "batchId": row["batch_id"],
    }


def list_points(conn: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    rows = fetch_rows(
        conn,
        """
        SELECT *
        FROM std_point_catalog
        WHERE indicator_code = ?
        ORDER BY
          CASE point_type
            WHEN 'YC' THEN 1
            WHEN 'YX' THEN 2
            WHEN 'YK' THEN 3
            WHEN 'YM' THEN 4
            ELSE 99
          END,
          station_code,
          point_id
        """,
        (INDICATOR_CODE,),
    )
    station_map = load_station_display_map(conn)
    return [point_record_to_summary(enrich_point_display(row, station_map)) for row in rows]


def latest_point_batch(conn: duckdb.DuckDBPyConnection) -> str | None:
    return fetch_one_value(
        conn,
        "SELECT batch_id FROM std_point_catalog WHERE indicator_code = ? ORDER BY batch_id DESC LIMIT 1",
        (INDICATOR_CODE,),
    )


def point_type_payloads(points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    count_map: dict[str, int] = {}
    for point in points:
        count_map[point["pointType"]] = count_map.get(point["pointType"], 0) + 1
    return [
        {
            "key": item.key,
            "label": item.label,
            "summary": item.summary,
            "statusNote": item.status_note,
            "recordCount": count_map.get(item.key, 0),
        }
        for item in POINT_TYPE_CONFIGS
    ]


def overview_payload(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    point_rows = list_points(conn)
    point_ids = tuple(point["pointId"] for point in point_rows)
    evidence_count = 0
    if point_ids:
        evidence_count = int(
            fetch_one_value(
                conn,
                f"SELECT COUNT(*) FROM std_point_evidence WHERE point_id IN ({','.join(['?'] * len(point_ids))})",
                point_ids,
            )
            or 0
        )
    confirmed_count = sum(1 for row in point_rows if row["mappingStatus"] == "CONFIRMED")
    return {
        "pageStats": {
            "pointTypes": len(POINT_TYPE_CONFIGS),
            "pointCount": len(point_rows),
            "confirmedCount": confirmed_count,
            "evidenceCount": evidence_count,
            "indicatorCount": 1,
            "rawValueCount": int(
                fetch_one_value(conn, "SELECT COUNT(*) FROM ts_raw_value WHERE indicator_code = ?", (INDICATOR_CODE,)) or 0
            ),
            "qualityResultCount": int(
                fetch_one_value(conn, "SELECT COUNT(*) FROM ts_quality_result WHERE indicator_code = ?", (INDICATOR_CODE,)) or 0
            ),
            "latestBatch": latest_point_batch(conn),
        },
        "types": point_type_payloads(point_rows),
        "points": point_rows,
    }


def evidence_rows(conn: duckdb.DuckDBPyConnection, point_id: str) -> list[dict[str, Any]]:
    rows = fetch_rows(
        conn,
        """
        SELECT layer, source_file, source_sheet, match_method, match_field, match_value, note, verdict, confidence
        FROM std_point_evidence
        WHERE point_id = ?
        ORDER BY
          CASE layer
            WHEN 'SPIC桥接' THEN 1
            WHEN 'CUR明细' THEN 2
            WHEN '候选测点' THEN 3
            WHEN '辅助复用' THEN 4
            ELSE 99
          END,
          source_file,
          match_field
        """,
        (point_id,),
    )
    return [
        {
            "pointId": point_id,
            "layer": row["layer"],
            "sourceFile": row["source_file"],
            "sourceSheet": row["source_sheet"],
            "matchMethod": row["match_method"],
            "matchField": row["match_field"],
            "matchValue": row["match_value"],
            "note": row["note"],
            "verdict": row["verdict"],
            "confidence": row["confidence"],
        }
        for row in rows
    ]


def indicator_binding(conn: duckdb.DuckDBPyConnection, indicator_code: str | None) -> dict[str, Any] | None:
    if not indicator_code:
        return None
    rows = fetch_rows(
        conn,
        """
        SELECT indicator_code, indicator_name, indicator_category, unit, sample_freq, status, formula_desc, version_no
        FROM cfg_indicator
        WHERE indicator_code = ?
        ORDER BY version_no DESC
        LIMIT 1
        """,
        (indicator_code,),
    )
    if not rows:
        return None
    row = rows[0]
    binding_count = int(
        fetch_one_value(conn, "SELECT COUNT(*) FROM cfg_indicator_binding WHERE indicator_code = ?", (indicator_code,)) or 0
    )
    return {
        "indicatorCode": row["indicator_code"],
        "indicatorName": row["indicator_name"],
        "indicatorCategory": row["indicator_category"],
        "unit": row["unit"],
        "sampleFreq": row["sample_freq"],
        "status": row["status"],
        "formulaDesc": row["formula_desc"],
        "versionNo": row["version_no"],
        "bindingCount": binding_count,
    }


def time_series_state(conn: duckdb.DuckDBPyConnection, point_id: str) -> dict[str, Any]:
    raw_value_count = int(fetch_one_value(conn, "SELECT COUNT(*) FROM ts_raw_value WHERE point_id = ?", (point_id,)) or 0)
    quality_result_count = int(
        fetch_one_value(conn, "SELECT COUNT(*) FROM ts_quality_result WHERE point_id = ?", (point_id,)) or 0
    )
    last_raw_ts = fetch_one_value(conn, "SELECT MAX(ts) FROM ts_raw_value WHERE point_id = ?", (point_id,))
    last_quality_ts = fetch_one_value(conn, "SELECT MAX(ts) FROM ts_quality_result WHERE point_id = ?", (point_id,))
    latest_raw_batch = fetch_one_value(
        conn,
        "SELECT batch_id FROM ts_raw_value WHERE point_id = ? ORDER BY created_at DESC LIMIT 1",
        (point_id,),
    )
    latest_quality_batch = fetch_one_value(
        conn,
        "SELECT batch_id FROM ts_quality_result WHERE point_id = ? ORDER BY checked_at DESC LIMIT 1",
        (point_id,),
    )
    return {
        "rawValueCount": raw_value_count,
        "qualityResultCount": quality_result_count,
        "lastRawTs": last_raw_ts,
        "lastQualityTs": last_quality_ts,
        "latestRawBatch": latest_raw_batch,
        "latestQualityBatch": latest_quality_batch,
        "rawStatus": "已有历史数据" if raw_value_count else "暂无历史数据",
        "qualityStatus": "已有质检结果" if quality_result_count else "暂无质检结果",
    }


def history_summary(conn: duckdb.DuckDBPyConnection, point_id: str) -> dict[str, Any]:
    rows = fetch_rows(
        conn,
        """
        SELECT
          COUNT(*) AS row_count,
          MIN(ts) AS min_ts,
          MAX(ts) AS max_ts,
          MAX(created_at) AS latest_created_at
        FROM ts_raw_value
        WHERE point_id = ?
        """,
        (point_id,),
    )
    summary = rows[0] if rows else {"row_count": 0, "min_ts": None, "max_ts": None, "latest_created_at": None}
    latest_row = fetch_rows(
        conn,
        """
        SELECT ts, value, unit
        FROM ts_raw_value
        WHERE point_id = ?
        ORDER BY ts DESC, created_at DESC
        LIMIT 1
        """,
        (point_id,),
    )
    latest = latest_row[0] if latest_row else {}
    return {
        "rowCount": int(summary["row_count"] or 0),
        "minTs": summary["min_ts"],
        "maxTs": summary["max_ts"],
        "latestCreatedAt": summary["latest_created_at"],
        "latestTs": latest.get("ts"),
        "latestValue": latest.get("value"),
        "latestUnit": latest.get("unit"),
    }


def history_rows(conn: duckdb.DuckDBPyConnection, point_id: str) -> list[dict[str, Any]]:
    rows = fetch_rows(
        conn,
        """
        SELECT
          id,
          ts,
          value,
          unit,
          quality_flag,
          batch_id,
          hist_table,
          hist_field,
          data_source,
          created_at
        FROM ts_raw_value
        WHERE point_id = ?
        ORDER BY ts DESC, created_at DESC
        """,
        (point_id,),
    )
    return [
        {
            "id": row["id"],
            "ts": row["ts"],
            "value": row["value"],
            "unit": row["unit"],
            "qualityFlag": row["quality_flag"],
            "batchId": row["batch_id"],
            "histTable": row["hist_table"],
            "histField": row["hist_field"],
            "dataSource": row["data_source"],
            "createdAt": row["created_at"],
        }
        for row in rows
    ]


def business_overview(point: dict[str, Any], history: dict[str, Any], time_state: dict[str, Any]) -> dict[str, Any]:
    return {
        "displayName": point["displayName"],
        "standardPointDisplayId": point["displayName"],
        "samplePointId": point["samplePointId"],
        "sampleIdLabel": point["sampleIdLabel"],
        "pointTypeLabel": point["pointTypeLabel"],
        "stationDisplayName": point["stationDisplayName"],
        "indicatorCode": point["indicatorCode"],
        "pointRole": point["pointRole"],
        "pointId": point["pointId"],
        "historyStatus": time_state["rawStatus"],
        "historyRange": (f"{history['minTs']} ~ {history['maxTs']}" if history["rowCount"] else None),
        "realtimeReadiness": "已配置实时准备态" if point["rtPointId"] else "未配置实时准备态",
    }


def relation_display(point: dict[str, Any]) -> dict[str, Any]:
    return {
        "stationDisplayName": point["stationDisplayName"],
        "dispatchDisplayName": point["dispatchDisplayName"],
        "tradingDisplayName": point["tradingDisplayName"],
        "objectTypeLabel": OBJECT_TYPE_LABELS.get(point["mdEntityType"], point["mdEntityType"] or "-"),
    }


def realtime_readiness(point: dict[str, Any], time_state: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusLabel": "已配置实时接入锚点" if point["rtPointId"] else "未配置实时接入锚点",
        "mappingStatus": point["mappingStatus"],
        "hasRtPointId": bool(point["rtPointId"]),
        "qualityStatus": time_state["qualityStatus"],
        "lastQualityTs": time_state["lastQualityTs"],
    }


def technical_mapping(point: dict[str, Any]) -> dict[str, Any]:
    return {
        "stationCode": point["stationCode"],
        "mdEntityType": point["mdEntityType"],
        "mdCode": point["mdCode"],
        "pointNameStd": point["pointNameStd"],
        "rawName": point["rawName"],
        "histTable": point["histTable"],
        "histField": point["histField"],
        "rtPointId": point["rtPointId"],
        "sourceSystem": point["sourceSystem"],
        "deviceName": point["deviceName"],
        "signalName": point["signalName"],
        "rdfId": point["rdfId"],
        "localPointNo": point["localPointNo"],
        "bayName": point["bayName"],
    }


def sample_field_rows(point: dict[str, Any]) -> list[dict[str, Any]]:
    config = point_sample_config(point["pointType"])
    columns = point_sample_columns(point["pointType"])
    sample_row = point.get("sampleRow") or {}
    if not config:
        return []

    key_fields = {item for item in [config.name_column, config.id_column, config.rdf_column] if item}
    key_fields.update({"中文名称", "厂站ID", "变电站ID", "厂站名", "数据点名"})
    rows: list[dict[str, Any]] = []
    for position, column in enumerate(columns, start=1):
        value = sample_row.get(column) if sample_row else None
        if column == config.name_column:
            source_note = "测点名称展示以该列为准，没有值则页面保持空白。"
        elif column == config.id_column:
            source_note = "该列是当前类型测点的样例点标识。"
        elif column == config.rdf_column:
            source_note = "该列用于和标准测点做稳定匹配。"
        elif sample_row:
            source_note = f"当前值来自 {config.file_name} 中已匹配的样例行。"
        else:
            source_note = f"当前只展示 {config.file_name} 的字段骨架，尚未匹配到样例行。"
        rows.append(
            {
                "key": f"{point['pointId']}-{position}",
                "fieldName": column,
                "label": column,
                "value": value or None,
                "hasValue": bool(value),
                "isKeyField": column in key_fields,
                "sourceNote": source_note,
                "sampleFileName": config.file_name,
                "sampleMatched": point["sampleMatched"],
            }
        )
    return rows


def enrich_single_point(conn: duckdb.DuckDBPyConnection, point_id: str) -> dict[str, Any]:
    rows = fetch_rows(
        conn,
        "SELECT * FROM std_point_catalog WHERE point_id = ? AND indicator_code = ?",
        (point_id, INDICATOR_CODE),
    )
    if not rows:
        raise KeyError(point_id)
    station_map = load_station_display_map(conn)
    enriched = enrich_point_display(rows[0], station_map)
    point = point_record_to_summary(enriched)
    point["sampleRow"] = enriched.get("sample_row")
    return point


def point_detail_payload(conn: duckdb.DuckDBPyConnection, point_id: str) -> dict[str, Any]:
    point = enrich_single_point(conn, point_id)
    time_state = time_series_state(conn, point_id)
    history = history_summary(conn, point_id)
    return {
        "point": {key: value for key, value in point.items() if key != "sampleRow"},
        "businessOverview": business_overview(point, history, time_state),
        "relationDisplay": relation_display(point),
        "realtimeReadiness": realtime_readiness(point, time_state),
        "sampleFieldRows": sample_field_rows(point),
        "technicalMapping": technical_mapping(point),
        "indicatorBinding": indicator_binding(conn, point.get("indicatorCode")),
        "timeSeriesState": time_state,
        "historySummary": history,
        "historyRows": history_rows(conn, point_id),
        "evidence": evidence_rows(conn, point_id),
    }


def resolve_payload(action: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    conn = connect_db()
    try:
        if action == "overview":
            return overview_payload(conn)
        if action == "detail":
            point_id = args.get("pointId")
            if not point_id:
                raise ValueError("Missing pointId.")
            return point_detail_payload(conn, point_id)
        raise ValueError(f"unknown action: {action}")
    finally:
        conn.close()


def api_response(action: str, args: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    args = args or {}
    try:
        payload = resolve_payload(action, args)
    except KeyError as exc:
        return 404, {"message": f'Unknown point "{exc.args[0]}".'}
    except ValueError as exc:
        return 400, {"message": str(exc)}
    except Exception as exc:
        if action == "overview":
            return 500, {"message": "Failed to read points overview from DuckDB.", "detail": str(exc)}
        return 500, {
            "message": f'Failed to read point "{args.get("pointId", "")}" from DuckDB.',
            "detail": str(exc),
        }
    return 200, payload


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("usage: points_api.py <overview|detail> [json-args]")

    action = sys.argv[1]
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    payload = resolve_payload(action, args)
    dump_json(payload, sys.stdout)


if __name__ == "__main__":
    main()
