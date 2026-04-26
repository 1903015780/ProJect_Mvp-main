"""
主数据导入/校验辅助函数。

仅服务于 10/11/12 号主数据脚本，不参与 00-05 业务流水线。
"""
from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

import duckdb
from openpyxl import load_workbook

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "db" / "local.duckdb"
WORKBOOK_PATH = PROJECT_ROOT / "docs" / "1主数据初始化" / "主数据-楼王海翔大有主数据.xlsx"
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"

SOURCE_FILE_VERSION = WORKBOOK_PATH.name

STATION_CODE_BY_SITE_CODE = {
    "30000232": "SPICJSCZ012",
    "40000798": "SPICJSCZ037",
    "30000241": "SPICJSCZ003",
}

PROJECT_PHASE_MAP = {
    "质保内运行": "IN_WARRANTY",
    "出质保": "OUT_OF_WARRANTY",
    "核准": "APPROVED",
    "设计": "DESIGN",
    "安装": "INSTALLING",
    "调试": "COMMISSIONING",
    "前期": "PRELIMINARY",
    "建设中": "UNDER_CONSTRUCTION",
    "并网投运": "GRID_CONNECTED",
    "改扩建": "RETROFIT",
}

ASSET_STATUS_MAP = {
    "在运": "IN_OPERATION",
    "在建": "UNDER_CONSTRUCTION",
    "退役": "RETIRED",
    "备用": "STANDBY",
    "检修": "MAINTENANCE",
    "生产": "PRODUCTION",
    "工程": "ENGINEERING",
    "废除": "SCRAPPED",
}

STATION_TYPE_MAP = {
    "风电": "WIND",
    "光伏": "PV",
    "储能": "STORAGE",
    "海上风电": "WIND",
    "陆上风电": "WIND",
    "渔光互补": "PV",
}

COOLING_TYPE_MAP = {
    "ONAN": "ONAN",
    "KFAF": "KFAF",
    "AN/AF": "AN_AF",
    "油浸式": "OIL_IMMERSED",
    "水冷散热": "WATER_COOLED",
    "风冷散热": "AIR_COOLED",
    "风冷": "AIR_COOLED",
    "液冷": "LIQUID_COOLED",
}

LINE_TYPE_MAP = {
    "送出线路": "OUTGOING_LINE",
    "集电线路": "COLLECTOR_LINE",
    "并网出线": "GRID_CONNECTION_LINE",
    "海缆线路": "SUBMARINE_CABLE",
    "母线": "BUSBAR",
    "母联分段开关": "BUS_COUPLER",
    "汇集线": "TRUNK_LINE",
}

TRANS_TYPE_MAP = {
    "主变": "MAIN_TRANSFORMER",
    "高抗": "HIGH_REACTOR",
    "站用变": "STATION_SERVICE_TRANSFORMER",
    "低抗": "LOW_REACTOR",
    "站备变": "STANDBY_TRANSFORMER",
}

INVERTER_TYPE_MAP = {
    "集中式逆变器": "CENTRAL",
    "组串式逆变器": "STRING",
    "集散式逆变器": "DISTRIBUTED",
}

AUTO_SYS_TYPE_MAP = {
    "升压站监控后台": "BOOSTER_MONITOR",
    "风机scada系统": "WIND_SCADA",
    "功率预测系统": "POWER_FORECAST",
    "AGC/AVC系统": "AGC_AVC",
    "SVG系统": "SVG_MONITOR",
    "一次调频系统": "PRIMARY_FREQUENCY",
    "风机能管平台": "WIND_ENERGY_MGMT",
    "光伏监控后台": "PV_MONITOR",
}

STORAGE_TECH_MAP = {
    "电化学储能": "ELECTROCHEMICAL",
    "物理储能": "PHYSICAL",
}

BATTERY_TYPE_MAP = {
    "磷酸铁锂": "LFP",
    "铅酸": "LEAD_ACID",
    "铅炭": "LEAD_CARBON",
    "三元": "NMC",
}

DICT_NORMALIZERS = {
    "PROJECT_PHASE": PROJECT_PHASE_MAP,
    "ASSET_STATUS": ASSET_STATUS_MAP,
    "STATION_TYPE": STATION_TYPE_MAP,
    "COOLING_TYPE": COOLING_TYPE_MAP,
    "LINE_TYPE": LINE_TYPE_MAP,
    "TRANS_TYPE": TRANS_TYPE_MAP,
    "INVERTER_TYPE": INVERTER_TYPE_MAP,
    "AUTO_SYS_TYPE": AUTO_SYS_TYPE_MAP,
    "STORAGE_TECH": STORAGE_TECH_MAP,
    "BATTERY_TYPE": BATTERY_TYPE_MAP,
}

EQUIPMENT_SHEET_CONFIG = {
    "4-新能源升压站基础信息": {
        "equip_type": "BOOSTER_SUB",
        "entity_type": "BV",
        "name_fields": ["标准化名称", "场站名称"],
        "std_name_field": "标准化名称",
    },
    "5-馈线及集电线路": {
        "equip_type": "FEEDER",
        "entity_type": "FD",
        "name_fields": ["设备名称", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "6-主变、站用变及电抗器信息": {
        "equip_type": "MAIN_TRANS",
        "entity_type": "TR",
        "name_fields": ["设备名称", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "7-SVG信息": {
        "equip_type": "SVG",
        "entity_type": "SV",
        "name_fields": ["设备名称", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "8-风机信息": {
        "equip_type": "WIND_TURBINE",
        "entity_type": "WT",
        "name_fields": ["设备名称", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "9-箱变信息": {
        "equip_type": "BOX_TRANS",
        "entity_type": "BT",
        "name_fields": ["箱变名称", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "10-逆变器信息": {
        "equip_type": "INVERTER",
        "entity_type": "IV",
        "name_fields": ["设备名称", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "11-直流汇流箱信息": {
        "equip_type": "DC_COMBINER",
        "entity_type": "DC",
        "name_fields": ["汇流箱名称", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "12-交流汇流箱信息": {
        "equip_type": "AC_COMBINER",
        "entity_type": "AC",
        "name_fields": ["交流汇流箱名称", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "13-直流系统和UPS系统信息": {
        "equip_type": "DC_SYSTEM",
        "entity_type": "DU",
        "name_fields": ["设备名称", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "14-400V站用电系统及配套设备信息": {
        "equip_type": "LV_SYSTEM",
        "entity_type": "LV",
        "name_fields": ["设备名称", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "15-场站综合自动化监控系统信息": {
        "equip_type": "AUTO_SYS",
        "entity_type": "AS",
        "name_fields": ["系统类型", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "16-测风激光雷达、辐照仪信息": {
        "equip_type": "WEATHER",
        "entity_type": "MT",
        "name_fields": ["设备名称", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "17-储能系统信息": {
        "equip_type": "ENERGY_STORAGE",
        "entity_type": "ES",
        "name_fields": ["配置类型", "标准化名称"],
        "std_name_field": "标准化名称",
    },
    "18-故障录波装置": {
        "equip_type": "FAULT_RECORDER",
        "entity_type": "FR",
        "name_fields": ["录波装置名称", "标准化名称"],
        "std_name_field": "标准化名称",
    },
}

EQUIPMENT_SHEET_ORDER = [
    "4-新能源升压站基础信息",
    "6-主变、站用变及电抗器信息",
    "7-SVG信息",
    "13-直流系统和UPS系统信息",
    "14-400V站用电系统及配套设备信息",
    "18-故障录波装置",
    "5-馈线及集电线路",
    "9-箱变信息",
    "8-风机信息",
    "12-交流汇流箱信息",
    "10-逆变器信息",
    "11-直流汇流箱信息",
    "15-场站综合自动化监控系统信息",
    "16-测风激光雷达、辐照仪信息",
    "17-储能系统信息",
]


def connect_db(db_path: Path | str = DB_PATH) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(db_path))


def normalize_header(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip().replace("*", "").replace(" ", "").replace("\u3000", "")
    return text


def clean_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped or stripped == "/":
            return None
        return stripped
    return value


def workbook_records(sheet_name: str, workbook_path: Path | str = WORKBOOK_PATH) -> list[dict[str, Any]]:
    wb = load_workbook(workbook_path, data_only=True)
    actual_sheet_name = None
    target = normalize_header(sheet_name)
    for candidate in wb.sheetnames:
        if normalize_header(candidate) == target:
            actual_sheet_name = candidate
            break
    if actual_sheet_name is None:
        raise KeyError(f"Sheet not found: {sheet_name}")
    ws = wb[actual_sheet_name]
    raw_headers = next(ws.iter_rows(min_row=2, max_row=2, values_only=True))
    headers = [normalize_header(item) for item in raw_headers]
    rows: list[dict[str, Any]] = []
    for row_no, row in enumerate(ws.iter_rows(min_row=3, values_only=True), start=3):
        record = {}
        non_empty = False
        for idx, header in enumerate(headers):
            if not header:
                continue
            value = clean_value(row[idx])
            if value is not None:
                non_empty = True
            record[header] = value
        if non_empty:
            record["_source_row_no"] = row_no
            rows.append(record)
    return rows


def first_present(record: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = clean_value(record.get(normalize_header(key)))
        if value is not None:
            return value
    return None


def parse_int(value: Any) -> int | None:
    value = clean_value(value)
    if value is None:
        return None
    try:
        return int(float(str(value).replace(",", "")))
    except ValueError:
        return None


def parse_float(value: Any) -> float | None:
    value = clean_value(value)
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace(",", "")
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return None
    return float(match.group(0))


def parse_date(value: Any) -> date | None:
    value = clean_value(value)
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def parse_voltage_code(value: Any) -> str | None:
    value = clean_value(value)
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return str(value).rstrip("0").rstrip(".")
    match = re.search(r"(\d+(?:\.\d+)?)", str(value))
    return match.group(1) if match else None


def normalize_dict_value(dict_type: str, raw_value: Any) -> str | None:
    raw_value = clean_value(raw_value)
    if raw_value is None:
        return None
    if dict_type == "VOLTAGE_LEVEL":
        return parse_voltage_code(raw_value)
    mapping = DICT_NORMALIZERS.get(dict_type)
    if mapping is None:
        return str(raw_value)
    return mapping.get(str(raw_value))


def to_json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, default=str, sort_keys=True)


def next_run_id(step: str) -> tuple[str, str]:
    run_id = f"RUN-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    return run_id, f"{run_id}-{step}"


def insert_log_batch_start(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str,
    run_id: str,
    batch_type: str,
    source_file: str,
    station_codes: str,
    note: str,
) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO log_batch (
            batch_id, run_id, batch_type, source_file, data_source,
            station_codes, indicator_codes, started_at, finished_at, status,
            total_points, ok_count, err_count, note
        ) VALUES (?, ?, ?, ?, NULL, ?, NULL, NOW(), NULL, 'RUNNING', 0, 0, 0, ?)
        """,
        [batch_id, run_id, batch_type, source_file, station_codes, note],
    )


def finish_log_batch(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str,
    status: str,
    total_points: int,
    ok_count: int,
    err_count: int,
    note: str,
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


def stage_row(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str,
    source_sheet: str,
    source_row_no: int,
    raw_data: dict[str, Any],
    error_type: str,
    error_field: str,
    error_value: Any,
    suggested_action: str,
    staging_counter: list[int],
) -> None:
    staging_counter[0] += 1
    staging_id = f"STG-{batch_id}-{staging_counter[0]:05d}"
    conn.execute(
        """
        INSERT OR REPLACE INTO md_staging (
            staging_id, source_file_version, source_sheet, source_row_no, raw_data_json,
            error_type, error_field, error_value, suggested_action, batch_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            staging_id,
            SOURCE_FILE_VERSION,
            source_sheet,
            source_row_no,
            to_json(raw_data),
            error_type,
            error_field,
            None if error_value is None else str(error_value),
            suggested_action,
            batch_id,
        ],
    )


def log_row_changes(
    conn: duckdb.DuckDBPyConnection,
    *,
    table_name: str,
    record_id: str,
    changes: list[tuple[str, Any, Any]],
    batch_id: str,
    change_counter: list[int],
) -> None:
    for field_name, old_value, new_value in changes:
        change_counter[0] += 1
        change_id = f"CL-{batch_id}-{change_counter[0]:06d}"
        conn.execute(
            """
            INSERT INTO md_change_log (
                change_id, table_name, record_id, field_name, old_value, new_value,
                changed_by, changed_at, batch_id, remark
            ) VALUES (?, ?, ?, ?, ?, ?, 'pipeline', NOW(), ?, NULL)
            """,
            [
                change_id,
                table_name,
                record_id,
                field_name,
                None if old_value is None else str(old_value),
                None if new_value is None else str(new_value),
                batch_id,
            ],
        )


def fetch_existing_row(
    conn: duckdb.DuckDBPyConnection,
    table_name: str,
    key_column: str,
    key_value: Any,
    columns: list[str],
) -> dict[str, Any] | None:
    sql = f"SELECT {', '.join(columns)} FROM {table_name} WHERE {key_column} = ?"
    row = conn.execute(sql, [key_value]).fetchone()
    if row is None:
        return None
    return dict(zip(columns, row))


def upsert_row(
    conn: duckdb.DuckDBPyConnection,
    *,
    table_name: str,
    key_column: str,
    row_data: dict[str, Any],
    batch_id: str,
    change_counter: list[int],
) -> None:
    columns = list(row_data.keys())
    existing = fetch_existing_row(conn, table_name, key_column, row_data[key_column], columns)
    if existing is None:
        changes = [("__INSERT__", None, row_data[key_column])]
    else:
        changes = [
            (column, existing[column], row_data[column])
            for column in columns
            if existing[column] != row_data[column]
        ]
    placeholders = ", ".join(["?"] * len(columns))
    update_assignments = ", ".join(
        [f"{column} = EXCLUDED.{column}" for column in columns if column != key_column]
        + (["updated_at = NOW()"] if "updated_at" in columns else [])
    )
    sql = (
        f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders}) "
        f"ON CONFLICT ({key_column}) DO UPDATE SET {update_assignments}"
    )
    conn.execute(sql, [row_data[column] for column in columns])
    if changes:
        log_row_changes(
            conn,
            table_name=table_name,
            record_id=str(row_data[key_column]),
            changes=changes,
            batch_id=batch_id,
            change_counter=change_counter,
        )


def build_station_lookup(conn: duckdb.DuckDBPyConnection) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT station_code, md_code, site_code, unit_code, station_name, station_name_master
          FROM md_station
        """
    ).fetchall()
    lookup: dict[str, dict[str, Any]] = {}
    for station_code, md_code, site_code, unit_code, station_name, station_name_master in rows:
        payload = {
            "station_code": station_code,
            "md_code": md_code,
            "site_code": site_code,
            "unit_code": unit_code,
            "station_name": station_name,
            "station_name_master": station_name_master,
        }
        for key in filter(None, [station_code, md_code, site_code, station_name, station_name_master]):
            lookup[str(key)] = payload
    return lookup


def build_phase_lookup(conn: duckdb.DuckDBPyConnection) -> tuple[dict[tuple[str, str], dict[str, Any]], list[dict[str, Any]]]:
    rows = conn.execute(
        """
        SELECT md_code, station_code, site_code, phase_no, phase_name
          FROM md_site_phase
         ORDER BY md_code
        """
    ).fetchall()
    lookup: dict[tuple[str, str], dict[str, Any]] = {}
    records: list[dict[str, Any]] = []
    for md_code, station_code, site_code, phase_no, phase_name in rows:
        payload = {
            "phase_md_code": md_code,
            "station_code": station_code,
            "site_code": site_code,
            "phase_no": phase_no,
            "phase_name": phase_name,
        }
        lookup[(site_code, phase_name)] = payload
        if phase_no is not None:
            lookup[(site_code, phase_no)] = payload
        records.append(payload)
    return lookup, records


def resolve_output_dir(db_path: Path | str = DB_PATH) -> Path:
    db_path = Path(db_path)
    if db_path.parent.name == "db":
        return db_path.parent.parent / "output"
    return db_path.parent / "output"


def ensure_output_dir(output_dir: Path | None = None) -> Path:
    target = output_dir or OUTPUT_DIR
    target.mkdir(parents=True, exist_ok=True)
    return target


def write_phase_mapping_csv(
    rows: list[dict[str, Any]],
    output_dir: Path | None = None,
) -> Path:
    output = ensure_output_dir(output_dir) / "phase_no_mapping.csv"
    with output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["station_code", "site_code", "phase_no", "phase_name", "phase_md_code"],
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "station_code": row["station_code"],
                    "site_code": row["site_code"],
                    "phase_no": row["phase_no"],
                    "phase_name": row["phase_name"],
                    "phase_md_code": row["phase_md_code"],
                }
            )
    return output


def split_related_names(raw_text: Any) -> list[str]:
    raw_text = clean_value(raw_text)
    if raw_text is None:
        return []
    unified = str(raw_text).replace("，", "、").replace(",", "、")
    return [item.strip() for item in unified.split("、") if item.strip()]


def normalize_equipment_name(raw_text: Any) -> str | None:
    raw_text = clean_value(raw_text)
    if raw_text is None:
        return None
    text = str(raw_text).strip().replace(" ", "").replace("\u3000", "")
    text = text.replace("以及对应的开关", "")
    text = (
        text.replace("Ⅰ", "I")
        .replace("Ⅱ", "II")
        .replace("Ⅲ", "III")
        .replace("Ⅳ", "IV")
        .replace("Ⅴ", "V")
        .replace("Ⅵ", "VI")
    )
    text = re.sub(r"#0+(\d+)", lambda m: f"#{int(m.group(1))}", text)
    return text


def equipment_name_aliases(raw_text: Any) -> set[str]:
    raw_text = clean_value(raw_text)
    if raw_text is None:
        return set()
    raw_name = str(raw_text).strip()
    aliases = {raw_name}
    normalized = normalize_equipment_name(raw_name)
    if normalized is not None:
        aliases.add(normalized)
    return aliases


def load_equipment_name_lookup(conn: duckdb.DuckDBPyConnection) -> dict[tuple[str, str], dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT station_code, md_code, entity_type, equip_name, equip_name_std
          FROM md_equipment
        """
    ).fetchall()
    lookup: dict[tuple[str, str], dict[str, Any]] = {}
    for station_code, md_code, entity_type, equip_name, equip_name_std in rows:
        payload = {"md_code": md_code, "entity_type": entity_type}
        for key in equipment_name_aliases(equip_name) | equipment_name_aliases(equip_name_std):
            lookup_key = (station_code, key)
            existing = lookup.get(lookup_key)
            if existing is None:
                lookup[lookup_key] = payload
            elif existing.get("md_code") != md_code:
                lookup[lookup_key] = {"md_code": None, "entity_type": None, "ambiguous": True}
    return lookup


def group_count_by_source_sheet(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    rows = conn.execute(
        "SELECT source_sheet, COUNT(*) FROM md_equipment GROUP BY source_sheet"
    ).fetchall()
    return {sheet: count for sheet, count in rows}


def report_lines_to_markdown(path: Path, title: str, lines: list[str]) -> None:
    ensure_output_dir(path.parent)
    with path.open("w", encoding="utf-8") as handle:
        handle.write(f"# {title}\n\n")
        for line in lines:
            handle.write(f"- {line}\n")
