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

try:
    from .json_safe import dump_json
except ImportError:  # pragma: no cover - script entrypoint
    from json_safe import dump_json

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "data" / "db" / "local.duckdb"
PREVIEW_ROW_LIMIT = 20

PIPELINE_ROOT = PROJECT_ROOT / "pipeline"
if str(PIPELINE_ROOT) not in sys.path:
    sys.path.append(str(PIPELINE_ROOT))

from master_data_support import EQUIPMENT_SHEET_CONFIG, EQUIPMENT_SHEET_ORDER, workbook_records


@dataclass(frozen=True)
class EntityConfig:
    key: str
    entity_type: str
    short_name: str
    full_name: str
    target_table: str
    source_sheet: str
    hierarchy: str
    parent_strategy: str
    summary: str


BASE_ENTITY_CONFIGS = {
    "unit": EntityConfig(
        key="unit",
        entity_type="U",
        short_name="三级单位",
        full_name="三级单位信息",
        target_table="md_unit",
        source_sheet="1-三级单位信息",
        hierarchy="组织主数据",
        parent_strategy="通过 parent_md_code 维护组织父级",
        summary="记录江苏新能源业务下的三级单位，是场站挂接和组织汇总的起点。",
    ),
    "station": EntityConfig(
        key="station",
        entity_type="S",
        short_name="场站基础",
        full_name="新能源场站基础信息",
        target_table="md_station",
        source_sheet="2-新能源场站基础信息",
        hierarchy="场站主数据",
        parent_strategy="通过 unit_id / unit_code 挂接上级单位",
        summary="承载场站身份、装机口径、调度和地理信息，是一阶段主数据页的核心对象。",
    ),
    "phase": EntityConfig(
        key="phase",
        entity_type="P",
        short_name="分期分区",
        full_name="分期分区信息",
        target_table="md_site_phase",
        source_sheet="3-分期分区信息",
        hierarchy="场站下分期对象",
        parent_strategy="通过 station_code / parent_md_code 归属场站",
        summary="描述每个场站的分期对象，用于装机容量和项目阶段的细分追踪。",
    ),
}

EQUIPMENT_ENTITY_PREFIX = "equipment::"


def equipment_entity_key(sheet_name: str) -> str:
    return f"{EQUIPMENT_ENTITY_PREFIX}{sheet_name}"


def is_equipment_entity(entity_key: str) -> bool:
    return entity_key.startswith(EQUIPMENT_ENTITY_PREFIX)


def equipment_sheet_from_key(entity_key: str) -> str:
    if not is_equipment_entity(entity_key):
        raise KeyError(entity_key)
    sheet_name = entity_key.split("::", 1)[1]
    if sheet_name not in EQUIPMENT_SHEET_CONFIG:
        raise KeyError(entity_key)
    return sheet_name


def display_sheet_name(sheet_name: str) -> str:
    return sheet_name.split("-", 1)[1] if "-" in sheet_name else sheet_name


def entity_config_for_key(entity_key: str) -> EntityConfig:
    if entity_key in BASE_ENTITY_CONFIGS:
        return BASE_ENTITY_CONFIGS[entity_key]
    if is_equipment_entity(entity_key):
        sheet_name = equipment_sheet_from_key(entity_key)
        config = EQUIPMENT_SHEET_CONFIG[sheet_name]
        return EntityConfig(
            key=entity_key,
            entity_type=config["entity_type"],
            short_name=display_sheet_name(sheet_name),
            full_name=sheet_name,
            target_table="md_equipment",
            source_sheet=sheet_name,
            hierarchy="设备主数据",
            parent_strategy="按 station_code、site_code、equip_type 归属场站和上级设备",
            summary=f"展示 {sheet_name} 对应设备对象的真实字段、样例记录和落库关系，统一来自 md_equipment。",
        )
    raise KeyError(entity_key)


def list_entity_configs() -> list[EntityConfig]:
    configs = [BASE_ENTITY_CONFIGS["unit"], BASE_ENTITY_CONFIGS["station"], BASE_ENTITY_CONFIGS["phase"]]
    configs.extend(entity_config_for_key(equipment_entity_key(sheet_name)) for sheet_name in EQUIPMENT_SHEET_ORDER)
    return configs


def table_scope_clause(config: EntityConfig) -> tuple[str, tuple[Any, ...]]:
    if config.target_table == "md_equipment" and config.source_sheet in EQUIPMENT_SHEET_CONFIG:
        return " WHERE source_sheet = ?", (config.source_sheet,)
    return "", ()

FIELD_LABELS = {
    "md_id": "主键ID",
    "md_code": "主数据编码",
    "parent_md_code": "父级主数据编码",
    "entity_type": "对象类型",
    "unit_code": "单位编码",
    "unit_full_name": "单位名称",
    "parent_unit_name": "父级单位名称",
    "unit_level": "单位层级",
    "unit_category": "单位类别",
    "wind_asset_cnt": "风电资产数",
    "pv_asset_cnt": "光伏资产数",
    "storage_asset_cnt": "储能资产数",
    "md_status": "主数据状态",
    "source_file_version": "来源文件版本",
    "source_sheet": "来源 Sheet",
    "source_row_no": "来源行号",
    "batch_id": "批次号",
    "created_at": "创建时间",
    "updated_at": "更新时间",
    "station_code": "场站编码",
    "site_code": "站址编码",
    "unit_id": "单位ID",
    "station_name": "场站名称",
    "station_name_master": "主数据场站名称",
    "station_type": "场站类型",
    "station_type_detail": "场站细分类型",
    "production_type": "生产类型",
    "elec_plant_name": "电站名称",
    "dispatch_code": "调度编码",
    "dispatch_name": "调度名称",
    "trading_code": "交易编码",
    "trading_name": "交易名称",
    "province_code": "省份编码",
    "province": "省份",
    "city": "城市",
    "county": "区县",
    "address": "地址",
    "timezone": "时区",
    "longitude": "经度",
    "latitude": "纬度",
    "altitude": "海拔",
    "neighboring_substation_name": "相邻变电站",
    "neighboring_substation_voltage": "相邻变电站电压",
    "cap_approved_mw": "核准容量(MW)",
    "cap_dc_mw": "直流容量(MW)",
    "cap_ac_mw": "交流容量(MW)",
    "installed_cap_mw": "装机容量(MW)",
    "voltage_high_kv": "高压侧电压(kV)",
    "voltage_low_kv": "低压侧电压(kV)",
    "commission_date": "投运日期",
    "commission_date_full": "完整投运时间",
    "project_phase": "项目阶段",
    "asset_status": "资产状态",
    "turbine_cnt": "风机数量",
    "box_trans_cnt": "箱变数量",
    "phase_no": "分期编号",
    "phase_name": "分期名称",
    "phase_name_std": "标准分期名称",
    "point_id": "标准测点ID",
    "equip_id": "设备ID",
    "equip_type": "设备类型",
    "point_name_std": "标准测点名称",
    "point_name_raw": "原始测点名称",
    "point_type": "测点类型",
    "source_system": "来源系统",
    "hist_table": "历史表",
    "hist_field": "历史字段",
    "rt_point_id": "实时点位ID",
    "indicator_code": "指标编码",
    "point_role": "测点角色",
    "formula_note": "公式说明",
    "unit": "单位",
    "sample_freq": "采样频率",
    "value_min": "最小值",
    "value_max": "最大值",
    "device_name": "设备名称",
    "signal_name": "信号名称",
    "rdf_id": "RDF标识",
    "local_point_no": "本地点号",
    "bay_name": "间隔名称",
    "is_verified": "是否核验",
    "mapping_status": "映射状态",
}

FIELD_DESCRIPTIONS = {
    "md_id": "数据库内部主键，用于在同一张表内稳定引用当前记录。",
    "md_code": "主数据业务编码，是跨表挂接和定位对象时最常用的键。",
    "parent_md_code": "当前对象的父级主数据编码，用来表达层级关系。",
    "entity_type": "对象所属类型，用于区分组织、场站、分期和测点等层级。",
    "station_code": "场站的统一编码，在分期和测点表里都会重复出现。",
    "unit_id": "上级单位的内部 ID，用于从场站表反查组织表。",
    "unit_code": "上级单位编码，适合做业务侧核对。",
    "source_sheet": "记录该行数据来自哪一个收资 Sheet，方便回到源文件定位。",
    "source_row_no": "记录源文件中的原始行号，用来做问题回溯。",
    "batch_id": "标识数据由哪次初始化或导入任务写入，用来做审计追踪。",
    "point_id": "标准测点的稳定标识，是测点质量结果和指标血缘的锚点。",
    "indicator_code": "测点当前绑定的指标编码，用于指标加工和血缘展示。",
}

PREVIEW_COLUMN_LABELS = {
    "_source_row_no": "来源行号",
}

TRACEABILITY_FIELDS = {"batch_id", "source_sheet", "source_row_no", "source_file_version", "created_at", "updated_at"}
RELATION_FIELDS = {"parent_md_code", "unit_id", "unit_code", "station_code", "site_code", "equip_id", "indicator_code"}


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
    return [
        {column: serialize(value) for column, value in zip(columns, row)}
        for row in cursor.fetchall()
    ]


def fetch_one_value(conn: duckdb.DuckDBPyConnection, sql: str, params: tuple[Any, ...] = ()) -> Any:
    row = conn.execute(sql, params).fetchone()
    return None if row is None else serialize(row[0])


def describe_table(conn: duckdb.DuckDBPyConnection, table_name: str) -> list[tuple[Any, ...]]:
    return conn.execute(f"DESCRIBE {table_name}").fetchall()


def latest_batch_summary(conn: duckdb.DuckDBPyConnection) -> dict[str, Any] | None:
    rows = fetch_rows(
        conn,
        """
        SELECT batch_id, run_id, status, started_at, finished_at, total_points, ok_count, err_count, note
        FROM log_batch
        ORDER BY started_at DESC
        LIMIT 1
        """,
    )
    return rows[0] if rows else None


def list_entities(conn: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    latest_batch = latest_batch_summary(conn)
    entities: list[dict[str, Any]] = []
    for config in list_entity_configs():
        where_clause, params = table_scope_clause(config)
        record_count = int(fetch_one_value(conn, f"SELECT COUNT(*) FROM {config.target_table}{where_clause}", params) or 0)
        entities.append(
            {
                "key": config.key,
                "entityType": config.entity_type,
                "shortName": config.short_name,
                "fullName": config.full_name,
                "targetTable": config.target_table,
                "sourceSheet": config.source_sheet,
                "hierarchy": config.hierarchy,
                "parentStrategy": config.parent_strategy,
                "recordCount": record_count,
                "status": "READY" if record_count > 0 else "EMPTY",
                "summary": config.summary,
                "lastSyncBatch": latest_batch["batch_id"] if latest_batch else "-",
            }
        )
    return entities


def page_stats(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    latest_batch = latest_batch_summary(conn)
    equipment_detail_rows = sum(len(workbook_records(sheet_name)) for sheet_name in EQUIPMENT_SHEET_ORDER)
    return {
        "entityTables": len(list_entity_configs()),
        "stations": int(fetch_one_value(conn, "SELECT COUNT(*) FROM md_station") or 0),
        "phases": int(fetch_one_value(conn, "SELECT COUNT(*) FROM md_site_phase") or 0),
        "equipmentRows": equipment_detail_rows,
        "latestBatch": latest_batch,
    }


def derive_field_tags(field_name: str, nullable: str, key_type: str | None) -> list[str]:
    tags: list[str] = []
    if nullable == "NO":
        tags.append("required")
    if key_type in {"PRI", "UNI"} or field_name in RELATION_FIELDS or field_name.endswith("_code") or field_name.endswith("_id"):
        tags.append("relation")
    if field_name in TRACEABILITY_FIELDS:
        tags.append("traceability")
    return tags


def field_description(field_name: str, table_name: str) -> str:
    if field_name in FIELD_DESCRIPTIONS:
        return FIELD_DESCRIPTIONS[field_name]
    return f"来自 {table_name} 的实际字段，页面直接读取 DuckDB 表结构和样例值展示。"


def table_preview_rows(
    conn: duckdb.DuckDBPyConnection,
    table_name: str,
    where_clause: str = "",
    params: tuple[Any, ...] = (),
) -> list[dict[str, Any]]:
    return fetch_rows(conn, f"SELECT * FROM {table_name}{where_clause} LIMIT {PREVIEW_ROW_LIMIT}", params)


def preview_column_label(field_name: str) -> str:
    if field_name in PREVIEW_COLUMN_LABELS:
        return PREVIEW_COLUMN_LABELS[field_name]
    return FIELD_LABELS.get(field_name, field_name)


def build_duckdb_detail_preview(
    config: EntityConfig,
    fields: list[dict[str, Any]],
    preview_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "source": "duckdb",
        "sourceLabel": f"DuckDB / {config.target_table}",
        "message": f"当前展示的是“{config.short_name}”在 DuckDB 中的前 {len(preview_rows)} 条真实记录。",
        "totalRows": len(preview_rows),
        "columns": [
            {
                "fieldName": field["fieldName"],
                "label": field["label"],
            }
            for field in fields
        ],
        "rows": preview_rows,
    }


def build_source_sheet_detail_preview(config: EntityConfig) -> dict[str, Any]:
    source_rows = workbook_records(config.source_sheet)
    preview_rows = [
        {key: serialize(value) for key, value in row.items()}
        for row in source_rows[:PREVIEW_ROW_LIMIT]
    ]
    first_row = preview_rows[0] if preview_rows else {}
    return {
        "source": "source_sheet",
        "sourceLabel": f"来源 Sheet / {config.source_sheet}",
        "message": (
            f"当前“{config.short_name}”在 DuckDB 中还没有落库记录，以下展示来源 Sheet "
            f"“{config.source_sheet}”的前 {len(preview_rows)} 条真实明细，共 {len(source_rows)} 条。"
        ),
        "totalRows": len(source_rows),
        "columns": [
            {
                "fieldName": field_name,
                "label": preview_column_label(field_name),
            }
            for field_name in first_row.keys()
        ],
        "rows": preview_rows,
    }


def build_empty_detail_preview(config: EntityConfig) -> dict[str, Any]:
    return {
        "source": "empty",
        "sourceLabel": f"DuckDB / {config.target_table}",
        "message": f"当前“{config.short_name}”还没有可展示的明细数据。",
        "totalRows": 0,
        "columns": [],
        "rows": [],
    }


def build_field_meta(
    conn: duckdb.DuckDBPyConnection,
    table_name: str,
    where_clause: str = "",
    params: tuple[Any, ...] = (),
) -> list[dict[str, Any]]:
    describe_rows = describe_table(conn, table_name)
    preview_rows = table_preview_rows(conn, table_name, where_clause, params)
    sample_row = preview_rows[0] if preview_rows else {}
    fields: list[dict[str, Any]] = []

    for position, row in enumerate(describe_rows, start=1):
        field_name, data_type, nullable, key_type, default_value, _extra = row
        tags = derive_field_tags(field_name, nullable, key_type)
        fields.append(
            {
                "key": f"{table_name}-{field_name}",
                "fieldName": field_name,
                "label": FIELD_LABELS.get(field_name, field_name),
                "dataType": data_type,
                "nullable": nullable == "YES",
                "keyType": key_type,
                "defaultValue": serialize(default_value),
                "sampleValue": serialize(sample_row.get(field_name)),
                "source": f"DuckDB / {table_name}.{field_name}",
                "description": field_description(field_name, table_name),
                "position": position,
                "tags": tags,
            }
        )
    return fields


def relation_notes(conn: duckdb.DuckDBPyConnection, entity_key: str) -> list[str]:
    if entity_key == "unit":
        linked_station_count = fetch_one_value(conn, "SELECT COUNT(*) FROM md_station WHERE unit_id IS NOT NULL")
        return [
            f"当前有 {linked_station_count} 条场站记录通过 unit_id 挂接到三级单位。",
            "组织层对象主要承担归属和汇总作用，页面优先展示 parent_md_code、unit_code 这类挂接锚点。",
        ]
    if entity_key == "station":
        phase_count = fetch_one_value(conn, "SELECT COUNT(*) FROM md_site_phase")
        equipment_count = fetch_one_value(conn, "SELECT COUNT(*) FROM md_equipment")
        return [
            f"分期表当前有 {phase_count} 条记录通过 station_code 关联到场站。",
            f"设备主数据当前有 {equipment_count} 条记录通过 station_code、site_code 等字段归属到场站。",
        ]
    if entity_key == "phase":
        return [
            "分期对象通过 station_code 和 parent_md_code 回到场站，是项目分期核对的主入口。",
            "同一场站可存在多条分期记录，页面会直接展示真实样例行。",
        ]
    if is_equipment_entity(entity_key):
        sheet_name = equipment_sheet_from_key(entity_key)
        return [
            f"{sheet_name} 统一落在 md_equipment 表中，页面按 source_sheet 精确过滤，不再把全部设备 Sheet 混在一起展示。",
            "设备对象通过 station_code、site_code、parent_md_code 和上级主数据挂接回场站与设备层级。",
        ]
    raise KeyError(entity_key)


def load_rules(conn: duckdb.DuckDBPyConnection, config: EntityConfig) -> list[str]:
    latest_batch = latest_batch_summary(conn)
    rules = [
        f"当前页面直接读取 DuckDB 表 `{config.target_table}`，不再依赖前端静态假数据。",
        f"来源 Sheet 口径按 `{config.source_sheet}` 展示，表结构实时来自库表 DESCRIBE 结果。",
    ]
    if latest_batch:
        rules.append(
            f"最近一次批次为 `{latest_batch['batch_id']}`，状态 `{latest_batch['status']}`，备注为“{latest_batch['note']}”。"
        )
    return rules


def validation_focus(entity_key: str, record_count: int) -> list[str]:
    checks = [
        "主键和唯一键字段优先展示，便于核对是否存在重复对象。",
        "所有非空字段会被自动标记为“必填字段”，便于聚焦真实约束。",
        "批次号、来源 Sheet、来源行号等追溯字段可直接在抽屉中核对。",
    ]
    if record_count == 0:
        checks.insert(0, "当前表没有落库记录，优先检查导入脚本是否已经写入该对象层。")
    elif is_equipment_entity(entity_key):
        checks.insert(0, "重点核对 source_sheet、equip_type、station_code 和 parent_md_code 是否保持同一设备口径。")
    elif entity_key == "station":
        checks.insert(0, "重点核对 station_code、unit_id、装机口径和地域字段是否完整。")
    return checks


def build_entity_detail(conn: duckdb.DuckDBPyConnection, entity_key: str) -> dict[str, Any]:
    config = entity_config_for_key(entity_key)
    entity_summary = next(item for item in list_entities(conn) if item["key"] == entity_key)
    where_clause, params = table_scope_clause(config)
    preview_rows = table_preview_rows(conn, config.target_table, where_clause, params)
    fields = build_field_meta(conn, config.target_table, where_clause, params)
    latest_batch = latest_batch_summary(conn)
    if preview_rows:
        detail_preview = build_duckdb_detail_preview(config, fields, preview_rows)
    elif is_equipment_entity(entity_key):
        detail_preview = build_source_sheet_detail_preview(config)
    else:
        detail_preview = build_empty_detail_preview(config)

    return {
        "entity": {
            **entity_summary,
            "relationNotes": relation_notes(conn, entity_key),
            "loadRules": load_rules(conn, config),
            "validationFocus": validation_focus(entity_key, entity_summary["recordCount"]),
            "latestSyncNote": latest_batch["note"] if latest_batch else "暂无批次信息",
        },
        "fields": fields,
        "previewRows": preview_rows,
        "detailPreview": detail_preview,
    }


def overview_payload(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    return {
        "pageStats": page_stats(conn),
        "entities": list_entities(conn),
    }


def resolve_payload(action: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    conn = connect_db()
    try:
        if action == "overview":
            return overview_payload(conn)
        if action == "entity":
            entity_key = args.get("key")
            if not entity_key:
                raise ValueError("Missing entity key.")
            return build_entity_detail(conn, entity_key)
        raise ValueError(f"unknown action: {action}")
    finally:
        conn.close()


def api_response(action: str, args: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    args = args or {}
    try:
        payload = resolve_payload(action, args)
    except KeyError as exc:
        return 404, {"message": f'Unknown entity "{exc.args[0]}".'}
    except ValueError as exc:
        return 400, {"message": str(exc)}
    except Exception as exc:
        if action == "overview":
            return 500, {
                "message": "Failed to read master data overview from DuckDB.",
                "detail": str(exc),
            }
        return 500, {
            "message": f'Failed to read entity "{args.get("key", "")}" from DuckDB.',
            "detail": str(exc),
        }
    return 200, payload


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("usage: master_data_api.py <overview|entity> [json-args]")

    action = sys.argv[1]
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    payload = resolve_payload(action, args)
    dump_json(payload, sys.stdout)


if __name__ == "__main__":
    main()
