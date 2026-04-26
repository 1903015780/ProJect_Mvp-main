"""
pipeline/10_load_master_org.py
作用：导入组织/场站/分期主数据（Sheet 1-3）
执行：python pipeline/10_load_master_org.py
"""
from __future__ import annotations

import argparse
from pathlib import Path

from master_data_support import (
    DB_PATH,
    SOURCE_FILE_VERSION,
    STATION_CODE_BY_SITE_CODE,
    WORKBOOK_PATH,
    build_phase_lookup,
    clean_value,
    connect_db,
    finish_log_batch,
    first_present,
    insert_log_batch_start,
    next_run_id,
    normalize_dict_value,
    parse_date,
    parse_float,
    parse_int,
    resolve_output_dir,
    stage_row,
    upsert_row,
    workbook_records,
    write_phase_mapping_csv,
)


def load_units(conn, batch_id: str, change_counter: list[int], staging_counter: list[int]) -> tuple[int, int]:
    success = 0
    staged = 0
    for record in workbook_records("1-三级单位信息", WORKBOOK_PATH):
        md_id = parse_int(record.get("md_id"))
        md_code = clean_value(record.get("md_code"))
        if md_id is None or md_code is None:
            staged += 1
            stage_row(
                conn,
                batch_id=batch_id,
                source_sheet="1-三级单位信息",
                source_row_no=record["_source_row_no"],
                raw_data=record,
                error_type="MISSING_KEY",
                error_field="md_id/md_code",
                error_value=None,
                suggested_action="补齐单位主键后重导",
                staging_counter=staging_counter,
            )
            continue
        row_data = {
            "md_id": md_id,
            "md_code": md_code,
            "parent_md_code": clean_value(record.get("parent_md_code")),
            "entity_type": clean_value(record.get("entity_type")) or "U",
            "unit_code": clean_value(record.get("unit_code")) or md_code,
            "unit_full_name": clean_value(record.get("本单位全称")),
            "parent_unit_name": clean_value(record.get("所属二级单位")),
            "unit_level": clean_value(record.get("本单位级别")),
            "unit_category": clean_value(record.get("单位分类")),
            "wind_asset_cnt": parse_int(record.get("风电资产数量")),
            "pv_asset_cnt": parse_int(record.get("光伏资产数量")),
            "storage_asset_cnt": parse_int(record.get("储能资产数量")),
            "md_status": "PUBLISHED",
            "source_file_version": SOURCE_FILE_VERSION,
            "source_sheet": "1-三级单位信息",
            "source_row_no": record["_source_row_no"],
            "batch_id": batch_id,
        }
        upsert_row(
            conn,
            table_name="md_unit",
            key_column="md_code",
            row_data=row_data,
            batch_id=batch_id,
            change_counter=change_counter,
        )
        success += 1
    return success, staged


def load_stations(conn, batch_id: str, change_counter: list[int], staging_counter: list[int]) -> tuple[int, int]:
    unit_lookup = {
        row[0]: row[1]
        for row in conn.execute("SELECT md_code, md_id FROM md_unit").fetchall()
    }
    success = 0
    staged = 0
    for record in workbook_records("2-新能源场站基础信息", WORKBOOK_PATH):
        site_code = clean_value(record.get("场站编码"))
        station_code = STATION_CODE_BY_SITE_CODE.get(str(site_code))
        project_phase = normalize_dict_value("PROJECT_PHASE", record.get("项目阶段"))
        asset_status = normalize_dict_value("ASSET_STATUS", record.get("资产状态"))
        station_type = normalize_dict_value("STATION_TYPE", record.get("产能类型")) or normalize_dict_value(
            "STATION_TYPE", record.get("场站类型")
        )
        if station_code is None:
            staged += 1
            stage_row(
                conn,
                batch_id=batch_id,
                source_sheet="2-新能源场站基础信息",
                source_row_no=record["_source_row_no"],
                raw_data=record,
                error_type="UNKNOWN_STATION_CODE",
                error_field="场站编码",
                error_value=site_code,
                suggested_action="补充 station_code 与 site_code 映射表",
                staging_counter=staging_counter,
            )
            continue
        if None in (project_phase, asset_status, station_type):
            staged += 1
            stage_row(
                conn,
                batch_id=batch_id,
                source_sheet="2-新能源场站基础信息",
                source_row_no=record["_source_row_no"],
                raw_data=record,
                error_type="DICT_MAPPING_MISSING",
                error_field="项目阶段/资产状态/场站类型",
                error_value=f"{record.get('项目阶段')}|{record.get('资产状态')}|{record.get('场站类型')}",
                suggested_action="补齐 dict_code 或标准化映射",
                staging_counter=staging_counter,
            )
            continue
        unit_code = clean_value(record.get("unit_code"))
        # Phase A 仍需保留系统内既有站码/调度码/交易码映射。
        # TODO: 后续改为从独立映射配置或主数据对照表加载，避免脚本内硬编码。
        row_data = {
            "station_code": station_code,
            "md_id": parse_int(record.get("md_id")),
            "md_code": clean_value(record.get("md_code")) or site_code,
            "site_code": site_code,
            "parent_md_code": clean_value(record.get("parent_md_code")),
            "entity_type": clean_value(record.get("entity_type")) or "S",
            "unit_id": unit_lookup.get(unit_code),
            "unit_code": unit_code,
            "station_name": {
                "30000232": "海翔如东H7",
                "40000798": "楼王光伏",
                "30000241": "大有风电",
            }[site_code],
            "station_name_master": clean_value(record.get("场站名称")),
            "station_type": station_type,
            "station_type_detail": clean_value(record.get("场站类型")),
            "production_type": clean_value(record.get("产能类型")),
            "elec_plant_name": {
                "30000232": "海翔如东H7风电站",
                "40000798": "楼王光伏电站",
                "30000241": "大有风电站",
            }[site_code],
            "dispatch_code": {
                "30000232": "SPICJSDD011",
                "40000798": "SPICJSDD036",
                "30000241": "SPICJSDD003",
            }[site_code],
            "dispatch_name": clean_value(record.get("调度名称")),
            "trading_code": {
                "30000232": "SPICJSJY019",
                "40000798": "SPICJSJY050",
                "30000241": "SPICJSJY003",
            }[site_code],
            "trading_name": {
                "30000232": "如东海翔海上风力发电有限公司(风电)",
                "40000798": "楼王光伏",
                "30000241": "国家电投集团响水新能源有限公司(风电)",
            }[site_code],
            "province_code": "JS",
            "province": clean_value(record.get("省")),
            "city": clean_value(record.get("城市")),
            "county": clean_value(record.get("地理位置（县）")),
            "address": clean_value(record.get("场站详细地址")),
            "timezone": clean_value(record.get("时区")),
            "longitude": clean_value(record.get("经度（°）")),
            "latitude": clean_value(record.get("纬度（°）")),
            "altitude": parse_float(record.get("海拔（m）")),
            "neighboring_substation_name": clean_value(record.get("对侧变电站名称")),
            "neighboring_substation_voltage": normalize_dict_value("VOLTAGE_LEVEL", record.get("对侧变电站电压等级")),
            "cap_approved_mw": parse_float(record.get("容量")),
            "cap_dc_mw": None,
            "cap_ac_mw": None,
            "installed_cap_mw": parse_float(record.get("容量")),
            "voltage_high_kv": None,
            "voltage_low_kv": None,
            "commission_date": parse_date(record.get("投产日期")),
            "commission_date_full": parse_date(record.get("全容量并网日期")),
            "project_phase": project_phase,
            "asset_status": asset_status,
            "turbine_cnt": None,
            "box_trans_cnt": None,
            "md_status": "PUBLISHED",
            "source_file_version": SOURCE_FILE_VERSION,
            "source_sheet": "2-新能源场站基础信息",
            "source_row_no": record["_source_row_no"],
            "batch_id": batch_id,
        }
        upsert_row(
            conn,
            table_name="md_station",
            key_column="station_code",
            row_data=row_data,
            batch_id=batch_id,
            change_counter=change_counter,
        )
        success += 1
    return success, staged


def load_phases(conn, batch_id: str, change_counter: list[int], staging_counter: list[int]) -> tuple[int, int]:
    station_lookup = {
        row[0]: row[1:]
        for row in conn.execute("SELECT md_code, station_code, site_code FROM md_station").fetchall()
    }
    success = 0
    staged = 0
    for record in workbook_records("3-分期分区信息", WORKBOOK_PATH):
        parent_md_code = clean_value(record.get("parent_md_code"))
        station_meta = station_lookup.get(parent_md_code)
        project_phase = normalize_dict_value("PROJECT_PHASE", record.get("项目阶段"))
        asset_status = normalize_dict_value("ASSET_STATUS", record.get("资产状态"))
        if station_meta is None or None in (project_phase, asset_status):
            staged += 1
            stage_row(
                conn,
                batch_id=batch_id,
                source_sheet="3-分期分区信息",
                source_row_no=record["_source_row_no"],
                raw_data=record,
                error_type="MISSING_PARENT_OR_DICT",
                error_field="parent_md_code/项目阶段/资产状态",
                error_value=f"{parent_md_code}|{record.get('项目阶段')}|{record.get('资产状态')}",
                suggested_action="先完成场站导入并确认字典映射",
                staging_counter=staging_counter,
            )
            continue
        station_code, site_code = station_meta
        phase_name = clean_value(record.get("分期名称"))
        phase_no = {"一期": "P1", "二期": "P2", "三期": "P3"}.get(phase_name)
        row_data = {
            "md_id": parse_int(record.get("md_id")),
            "md_code": clean_value(record.get("md_code")),
            "parent_md_code": parent_md_code,
            "entity_type": clean_value(record.get("entity_type")) or "P",
            "station_code": station_code,
            "site_code": site_code,
            "unit_code": clean_value(record.get("unit_code")),
            "phase_no": phase_no,
            "phase_name": phase_name,
            "phase_name_std": clean_value(record.get("标准化名称")) or phase_name,
            "installed_cap_mw": parse_float(record.get("装机容量（MW）")),
            "commission_date": parse_date(record.get("投产日期")),
            "project_phase": project_phase,
            "asset_status": asset_status,
            "md_status": "PUBLISHED",
            "source_file_version": SOURCE_FILE_VERSION,
            "source_sheet": "3-分期分区信息",
            "source_row_no": record["_source_row_no"],
            "batch_id": batch_id,
        }
        upsert_row(
            conn,
            table_name="md_site_phase",
            key_column="md_code",
            row_data=row_data,
            batch_id=batch_id,
            change_counter=change_counter,
        )
        success += 1
    return success, staged


def run(db_path: Path | str = DB_PATH) -> dict[str, int | str]:
    run_id, batch_id = next_run_id("MDMORG")
    conn = connect_db(db_path)
    change_counter = [0]
    staging_counter = [0]
    insert_log_batch_start(
        conn,
        batch_id=batch_id,
        run_id=run_id,
        batch_type="MDM_ORG",
        source_file=SOURCE_FILE_VERSION,
        station_codes="SPICJSCZ003,SPICJSCZ012,SPICJSCZ037",
        note="导入三级单位/场站/分期主数据",
    )

    unit_success, unit_staged = load_units(conn, batch_id, change_counter, staging_counter)
    station_success, station_staged = load_stations(conn, batch_id, change_counter, staging_counter)
    phase_success, phase_staged = load_phases(conn, batch_id, change_counter, staging_counter)

    _, phase_rows = build_phase_lookup(conn)
    csv_path = write_phase_mapping_csv(
        phase_rows,
        output_dir=resolve_output_dir(db_path),
    )

    total = unit_success + station_success + phase_success + unit_staged + station_staged + phase_staged
    ok_count = unit_success + station_success + phase_success
    err_count = unit_staged + station_staged + phase_staged
    finish_note = (
        f"units={unit_success}, stations={station_success}, phases={phase_success}, "
        f"staging={err_count}, phase_map={csv_path.name}"
    )
    finish_log_batch(
        conn,
        batch_id=batch_id,
        status="SUCCESS" if err_count == 0 else "FAILED",
        total_points=total,
        ok_count=ok_count,
        err_count=err_count,
        note=finish_note,
    )
    conn.close()
    return {
        "batch_id": batch_id,
        "unit_success": unit_success,
        "station_success": station_success,
        "phase_success": phase_success,
        "staged": err_count,
        "phase_map": str(csv_path),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-path", default=str(DB_PATH))
    args = parser.parse_args()
    result = run(args.db_path)
    print(result)
