"""
pipeline/11_load_master_equipment.py
作用：导入设备层主数据（Sheet 4-18）
执行：python pipeline/11_load_master_equipment.py
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from master_data_support import (
    DB_PATH,
    EQUIPMENT_SHEET_CONFIG,
    EQUIPMENT_SHEET_ORDER,
    SOURCE_FILE_VERSION,
    WORKBOOK_PATH,
    build_phase_lookup,
    build_station_lookup,
    clean_value,
    connect_db,
    equipment_name_aliases,
    finish_log_batch,
    first_present,
    insert_log_batch_start,
    load_equipment_name_lookup,
    next_run_id,
    normalize_dict_value,
    parse_date,
    parse_float,
    parse_int,
    stage_row,
    split_related_names,
    to_json,
    upsert_row,
    workbook_records,
)


def _station_meta(record, station_lookup):
    keys = [
        clean_value(record.get("site_code")),
        clean_value(record.get("所关联场站名称")),
        clean_value(record.get("所关联场站名称*")),
        clean_value(record.get("场站名称")),
        clean_value(record.get("所属场站名称")),
    ]
    for key in keys:
        if key is not None and key in station_lookup:
            return station_lookup[key]
    return None


def _resolve_phase(parent_md_code, phase_lookup, record, station_meta, phase_by_md_code):
    if parent_md_code and parent_md_code in phase_by_md_code:
        phase_md_code = phase_by_md_code[parent_md_code]
        if phase_md_code is None:
            return None, None
        for mapping in phase_lookup.values():
            if mapping["phase_md_code"] == phase_md_code:
                return mapping["phase_md_code"], mapping["phase_no"]
        return phase_md_code, None
    site_code = station_meta["site_code"]
    phase_raw = first_present(record, "所属分期/分区", "所属期", "phase_no", "分期名称")
    if phase_raw is None:
        return None, None
    mapping = phase_lookup.get((site_code, str(phase_raw)))
    if mapping is None:
        phase_no = {"一期": "P1", "二期": "P2", "三期": "P3"}.get(str(phase_raw))
        if phase_no is not None:
            mapping = phase_lookup.get((site_code, phase_no))
    if mapping is None:
        return None, None
    return mapping["phase_md_code"], mapping["phase_no"]


def _mw_to_kw(value):
    value = parse_float(value)
    return None if value is None else value * 1000.0


def _build_equipment_row(sheet_name, record, station_meta, phase_lookup, phase_by_md_code):
    config = EQUIPMENT_SHEET_CONFIG[sheet_name]
    parent_md_code = clean_value(record.get("parent_md_code"))
    phase_md_code, phase_no = _resolve_phase(parent_md_code, phase_lookup, record, station_meta, phase_by_md_code)
    equip_name = None
    for field in config["name_fields"]:
        equip_name = first_present(record, field)
        if equip_name is not None:
            break
    rated_power_kw = first_present(record, "额定功率（kW）", "额定输出功率")
    if rated_power_kw is not None:
        rated_power_kw = parse_float(rated_power_kw)
    else:
        rated_power_kw = _mw_to_kw(first_present(record, "额定功率（MW）", "PCS单机功率（MW）"))
    rated_capacity = parse_float(first_present(record, "额定容量", "额定容量(kVA)", "额定能量（MWh）", "电池舱单体容量（MWh）"))
    row_data = {
        "equip_id": clean_value(record.get("md_code")),
        "md_id": parse_int(record.get("md_id")),
        "md_code": clean_value(record.get("md_code")),
        "parent_md_code": parent_md_code,
        "entity_type": clean_value(record.get("entity_type")) or config["entity_type"],
        "station_code": station_meta["station_code"],
        "site_code": clean_value(record.get("site_code")) or station_meta["site_code"],
        "unit_code": clean_value(record.get("unit_code")) or station_meta["unit_code"],
        "phase_md_code": phase_md_code,
        "phase_no": phase_no,
        "equip_type": config["equip_type"],
        "equip_name": equip_name,
        "equip_name_std": first_present(record, config["std_name_field"]),
        "station_name": first_present(record, "所关联场站名称", "所关联场站名称*", "场站名称", "所属场站名称") or station_meta["station_name_master"],
        "erp_kks_code": first_present(record, "ERPkks编码", "ERPkss编码"),
        "new_kks_code": first_present(record, "新kks编码"),
        "manufacturer": first_present(
            record,
            "制造厂家",
            "风机制造商",
            "汇流箱厂家",
            "系统厂家",
            "集成商",
            "PCS供应商",
            "电芯制造商",
            "SVG型号",
        ),
        "model_no": first_present(record, "设备型号", "箱变型号", "机型", "型号", "汇流箱规格型号", "SVG型号"),
        "factory_no": first_present(record, "出厂编号"),
        "manufacture_date": parse_date(first_present(record, "生产日期", "出厂日期")),
        "line_type": normalize_dict_value("LINE_TYPE", record.get("线路类型")),
        "trans_type": normalize_dict_value("TRANS_TYPE", record.get("设备类型")),
        "inverter_type": normalize_dict_value("INVERTER_TYPE", record.get("设备类型")),
        "auto_sys_type": normalize_dict_value("AUTO_SYS_TYPE", record.get("系统类型")),
        "storage_tech": normalize_dict_value("STORAGE_TECH", record.get("储能技术")),
        "battery_type": normalize_dict_value("BATTERY_TYPE", record.get("储能电池类型")),
        "cooling_type": normalize_dict_value("COOLING_TYPE", record.get("冷却方式")),
        "voltage_level": normalize_dict_value("VOLTAGE_LEVEL", first_present(record, "馈线及集电线电压等级（kV）", "电压等级", "系统电压", "所属电压等级")),
        "voltage_high_kv": normalize_dict_value("VOLTAGE_LEVEL", record.get("高压侧电压等级")),
        "voltage_low_kv": normalize_dict_value("VOLTAGE_LEVEL", record.get("低压侧电压等级")),
        "rated_voltage": clean_value(first_present(record, "额定电压", "额定电压(最高运行电压)", "系统电压")),
        "max_voltage": clean_value(first_present(record, "最高运行电压", "最大直流输入电压")),
        "rated_current": clean_value(first_present(record, "额定电流", "直流支路电流值")),
        "rated_capacity": rated_capacity,
        "rated_power_kw": rated_power_kw,
        "input_channels": parse_int(record.get("直流输入路数")),
        "max_dc_inputs": parse_int(record.get("最大直流接入路数")),
        "actual_dc_inputs": parse_int(first_present(record, "实际直流接入路数", "已接入直流支路")),
        "capacity_kwp": parse_float(record.get("已接入容量")),
        "latitude": clean_value(first_present(record, "纬度（°）")),
        "longitude": clean_value(first_present(record, "经度（°）")),
        "altitude": parse_float(first_present(record, "海拔（m）")),
        "hub_height_m": parse_float(record.get("轮毂高度（m）")),
        "rotor_diameter_m": parse_float(record.get("叶轮直径（m）")),
        "cut_in_speed": parse_float(record.get("切入风速（m/s）")),
        "cut_out_speed": parse_float(record.get("切出风速（m/s）")),
        "connection_group": clean_value(record.get("连接组别")),
        "neutral_grounding_mode": clean_value(record.get("中性点接地方式")),
        "tap_changing_mode": clean_value(record.get("调压方式")),
        "response_speed": clean_value(record.get("响应速度")),
        "related_device_names": clean_value(record.get("关联设备")),
        "md_status": "PUBLISHED",
        "source_file_version": SOURCE_FILE_VERSION,
        "source_sheet": sheet_name,
        "source_row_no": record["_source_row_no"],
        "batch_id": None,
        "meta_json": to_json(record),
    }
    return row_data


def _validate_row(sheet_name, record, row_data, station_meta, known_md_codes):
    required = ["md_code", "equip_name", "station_code", "entity_type", "equip_type"]
    for field in required:
        if row_data[field] is None:
            return ("MISSING_REQUIRED", field, row_data[field], f"{sheet_name} 关键字段缺失")
    parent_md_code = row_data["parent_md_code"]
    if parent_md_code is not None and parent_md_code not in known_md_codes:
        return ("MISSING_PARENT", "parent_md_code", parent_md_code, "父级主数据未先入库")
    dict_checks = {
        "line_type": ("LINE_TYPE", record.get("线路类型")),
        "trans_type": ("TRANS_TYPE", record.get("设备类型") if sheet_name == "6-主变、站用变及电抗器信息" else None),
        "inverter_type": ("INVERTER_TYPE", record.get("设备类型") if sheet_name == "10-逆变器信息" else None),
        "auto_sys_type": ("AUTO_SYS_TYPE", record.get("系统类型") if sheet_name == "15-场站综合自动化监控系统信息" else None),
        "storage_tech": ("STORAGE_TECH", record.get("储能技术") if sheet_name == "17-储能系统信息" else None),
        "battery_type": ("BATTERY_TYPE", record.get("储能电池类型") if sheet_name == "17-储能系统信息" else None),
        "cooling_type": ("COOLING_TYPE", record.get("冷却方式")),
    }
    for field, (_, raw_value) in dict_checks.items():
        if clean_value(raw_value) is not None and row_data[field] is None:
            return ("DICT_MAPPING_MISSING", field, raw_value, "补齐字典值映射后重导")
    return None


def _upsert_relations(conn, fault_recorder_id, station_code, raw_text, batch_id, equipment_name_lookup):
    conn.execute("DELETE FROM fault_recorder_relation WHERE fault_recorder_id = ?", [fault_recorder_id])
    for seq, item in enumerate(split_related_names(raw_text), start=1):
        matched = None
        unresolved_text = item
        for alias in equipment_name_aliases(item):
            candidate = equipment_name_lookup.get((station_code, alias))
            if candidate is None:
                continue
            if candidate.get("ambiguous"):
                matched = {"ambiguous": True}
                break
            matched = candidate
            break
        conn.execute(
            """
            INSERT OR REPLACE INTO fault_recorder_relation (
                relation_id, fault_recorder_id, related_entity_type, related_md_code,
                related_raw_text, relation_seq, batch_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            [
                f"FRR-{fault_recorder_id}-{seq:03d}",
                fault_recorder_id,
                None if matched is None or matched.get("ambiguous") else matched["entity_type"],
                None if matched is None or matched.get("ambiguous") else matched["md_code"],
                None if matched is not None and not matched.get("ambiguous") else unresolved_text,
                seq,
                batch_id,
            ],
        )


def run(db_path: Path | str = DB_PATH) -> dict[str, object]:
    run_id, batch_id = next_run_id("MDMEQP")
    conn = connect_db(db_path)
    change_counter = [0]
    staging_counter = [0]
    insert_log_batch_start(
        conn,
        batch_id=batch_id,
        run_id=run_id,
        batch_type="MDM_EQUIP",
        source_file=SOURCE_FILE_VERSION,
        station_codes="SPICJSCZ003,SPICJSCZ012,SPICJSCZ037",
        note="导入设备层主数据（Sheet 4-18）",
    )

    station_lookup = build_station_lookup(conn)
    phase_lookup, phase_rows = build_phase_lookup(conn)
    phase_by_md_code = {row["phase_md_code"]: row["phase_md_code"] for row in phase_rows}
    known_md_codes = {
        value["md_code"] for value in station_lookup.values() if "md_code" in value
    } | {row["phase_md_code"] for row in phase_rows}
    summary = defaultdict(lambda: {"rows": 0, "success": 0, "staged": 0})

    for sheet_name in EQUIPMENT_SHEET_ORDER:
        for record in workbook_records(sheet_name, WORKBOOK_PATH):
            summary[sheet_name]["rows"] += 1
            station_meta = _station_meta(record, station_lookup)
            if station_meta is None:
                summary[sheet_name]["staged"] += 1
                stage_row(
                    conn,
                    batch_id=batch_id,
                    source_sheet=sheet_name,
                    source_row_no=record["_source_row_no"],
                    raw_data=record,
                    error_type="UNKNOWN_SITE",
                    error_field="site_code/场站名称",
                    error_value=first_present(record, "site_code", "所关联场站名称", "场站名称", "所属场站名称"),
                    suggested_action="先完成组织层导入并校正站点映射",
                    staging_counter=staging_counter,
                )
                continue
            row_data = _build_equipment_row(sheet_name, record, station_meta, phase_lookup, phase_by_md_code)
            row_data["batch_id"] = batch_id
            validation_error = _validate_row(sheet_name, record, row_data, station_meta, known_md_codes)
            if validation_error is not None:
                error_type, error_field, error_value, action = validation_error
                summary[sheet_name]["staged"] += 1
                stage_row(
                    conn,
                    batch_id=batch_id,
                    source_sheet=sheet_name,
                    source_row_no=record["_source_row_no"],
                    raw_data=record,
                    error_type=error_type,
                    error_field=error_field,
                    error_value=error_value,
                    suggested_action=action,
                    staging_counter=staging_counter,
                )
                continue
            upsert_row(
                conn,
                table_name="md_equipment",
                key_column="md_code",
                row_data=row_data,
                batch_id=batch_id,
                change_counter=change_counter,
            )
            known_md_codes.add(row_data["md_code"])
            phase_by_md_code[row_data["md_code"]] = row_data["phase_md_code"]
            summary[sheet_name]["success"] += 1

    equipment_name_lookup = load_equipment_name_lookup(conn)
    fault_recorders = conn.execute(
        """
        SELECT md_code, station_code, related_device_names
          FROM md_equipment
         WHERE equip_type = 'FAULT_RECORDER'
         ORDER BY md_code
        """
    ).fetchall()
    for fault_recorder_id, station_code, related_device_names in fault_recorders:
        _upsert_relations(
            conn,
            fault_recorder_id=fault_recorder_id,
            station_code=station_code,
            raw_text=related_device_names,
            batch_id=batch_id,
            equipment_name_lookup=equipment_name_lookup,
        )

    total = sum(item["rows"] for item in summary.values())
    ok_count = sum(item["success"] for item in summary.values())
    err_count = sum(item["staged"] for item in summary.values())
    note_parts = [
        f"{sheet}: {stats['success']}/{stats['rows']} success"
        for sheet, stats in summary.items()
    ]
    finish_log_batch(
        conn,
        batch_id=batch_id,
        status="SUCCESS" if err_count == 0 else "FAILED",
        total_points=total,
        ok_count=ok_count,
        err_count=err_count,
        note="; ".join(note_parts),
    )
    conn.close()
    return {"batch_id": batch_id, "summary": dict(summary), "staged": err_count}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-path", default=str(DB_PATH))
    args = parser.parse_args()
    print(run(args.db_path))
