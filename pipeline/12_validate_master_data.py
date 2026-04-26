"""
pipeline/12_validate_master_data.py
作用：执行主数据完整性校验并输出报告
执行：python pipeline/12_validate_master_data.py
"""
from __future__ import annotations

import argparse
from pathlib import Path

from master_data_support import (
    DB_PATH,
    EQUIPMENT_SHEET_ORDER,
    SOURCE_FILE_VERSION,
    WORKBOOK_PATH,
    connect_db,
    finish_log_batch,
    group_count_by_source_sheet,
    insert_log_batch_start,
    next_run_id,
    resolve_output_dir,
    report_lines_to_markdown,
    split_related_names,
    workbook_records,
)


def _status_rank(status: str) -> int:
    return {"PASS": 0, "WARN": 1, "FAIL": 2}[status]


def run(db_path: Path | str = DB_PATH) -> dict[str, object]:
    run_id, batch_id = next_run_id("MDMCHK")
    conn = connect_db(db_path)
    insert_log_batch_start(
        conn,
        batch_id=batch_id,
        run_id=run_id,
        batch_type="MDM_CHECK",
        source_file=SOURCE_FILE_VERSION,
        station_codes="SPICJSCZ003,SPICJSCZ012,SPICJSCZ037",
        note="执行主数据完整性校验",
    )

    checks: list[tuple[str, str, str]] = []

    # 10.1 抽样/总量校验
    expected_equipment = {sheet: len(workbook_records(sheet, WORKBOOK_PATH)) for sheet in EQUIPMENT_SHEET_ORDER}
    actual_equipment = group_count_by_source_sheet(conn)
    missing_counts = {
        sheet: (expected_equipment[sheet], actual_equipment.get(sheet, 0))
        for sheet in EQUIPMENT_SHEET_ORDER
        if expected_equipment[sheet] != actual_equipment.get(sheet, 0)
    }
    zero_row_sheets = [sheet for sheet, count in expected_equipment.items() if count == 0]
    if missing_counts:
        checks.append(("抽样校验", "FAIL", f"设备入库数量不一致: {missing_counts}"))
    else:
        checks.append(("抽样校验", "PASS", f"Sheet 4-18 入库总量一致，共 {sum(actual_equipment.values())} 条"))
    if zero_row_sheets:
        checks.append(("空 Sheet 提示", "WARN", f"以下 Sheet 当前无业务明细: {zero_row_sheets}"))

    # 10.2 重名校验
    duplicate_rows = conn.execute(
        """
        SELECT parent_md_code, equip_name, COUNT(*) AS cnt
          FROM md_equipment
         GROUP BY parent_md_code, equip_name
        HAVING COUNT(*) > 1
         ORDER BY cnt DESC, parent_md_code, equip_name
        """
    ).fetchall()
    if duplicate_rows:
        preview = ", ".join(f"{parent}/{name}={cnt}" for parent, name, cnt in duplicate_rows[:5])
        checks.append(("重名校验", "WARN", f"发现同父级重名设备，样例: {preview}"))
    else:
        checks.append(("重名校验", "PASS", "同父级下未发现重名设备"))

    # 10.3 风机关系校验
    chain_row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_cnt,
            SUM(
                CASE
                    WHEN bt.md_code IS NOT NULL
                     AND fd.md_code IS NOT NULL
                     AND ph.md_code IS NOT NULL THEN 1
                    ELSE 0
                END
            ) AS closed_cnt
          FROM md_equipment wt
          LEFT JOIN md_equipment bt ON bt.md_code = wt.parent_md_code
          LEFT JOIN md_equipment fd ON fd.md_code = bt.parent_md_code
          LEFT JOIN md_site_phase ph ON ph.md_code = fd.parent_md_code
         WHERE wt.equip_type = 'WIND_TURBINE'
        """
    ).fetchone()
    total_turbines, closed_cnt = chain_row
    if total_turbines == closed_cnt:
        checks.append(("风机关系校验", "PASS", f"全部 {total_turbines} 台风机完成 风机→箱变→馈线→分期 链路闭合"))
    else:
        checks.append(("风机关系校验", "FAIL", f"风机链路闭合 {closed_cnt}/{total_turbines}"))

    # 10.4 多值关系拆分
    expected_relations = 0
    for record in workbook_records("18-故障录波装置", WORKBOOK_PATH):
        expected_relations += len(split_related_names(record.get("关联设备")))
    actual_relations = conn.execute("SELECT COUNT(*) FROM fault_recorder_relation").fetchone()[0]
    unresolved_relations = conn.execute(
        "SELECT COUNT(*) FROM fault_recorder_relation WHERE related_md_code IS NULL"
    ).fetchone()[0]
    if actual_relations != expected_relations:
        checks.append(("多值关系拆分", "FAIL", f"关系拆分数量不一致，expected={expected_relations}, actual={actual_relations}"))
    elif unresolved_relations > 0:
        checks.append(("多值关系拆分", "WARN", f"关系拆分完成 {actual_relations} 条，但仍有 {unresolved_relations} 条仅保留原文"))
    else:
        checks.append(("多值关系拆分", "PASS", f"故障录波关联设备已拆分 {actual_relations} 条"))

    # 10.5 改名稳定性
    md_code_unique = conn.execute(
        "SELECT COUNT(*) = COUNT(DISTINCT md_code) FROM md_equipment"
    ).fetchone()[0]
    md_id_unique = conn.execute(
        "SELECT COUNT(*) = COUNT(DISTINCT md_id) FROM md_equipment WHERE md_id IS NOT NULL"
    ).fetchone()[0]
    if md_code_unique and md_id_unique:
        checks.append(("改名稳定性", "PASS", "md_code/md_id 保持唯一；二次导入稳定性由自动化测试覆盖"))
    else:
        checks.append(("改名稳定性", "FAIL", "md_code 或 md_id 唯一性被破坏"))

    # 10.6 编码边界校验
    overlapped_code_cnt = conn.execute(
        """
        SELECT COUNT(*)
          FROM md_equipment
         WHERE new_kks_code IS NOT NULL
           AND TRIM(COALESCE(new_kks_code, '')) <> ''
           AND md_code = new_kks_code
        """
    ).fetchone()[0]
    if overlapped_code_cnt == 0:
        checks.append(("编码边界校验", "PASS", "存在位置编码的设备中未发现 md_code 与 new_kks_code 混用"))
    else:
        checks.append(("编码边界校验", "WARN", f"发现 {overlapped_code_cnt} 条设备记录 md_code 与 new_kks_code 相同"))

    # 10.7 异常拦截
    staging_cnt = conn.execute("SELECT COUNT(*) FROM md_staging").fetchone()[0]
    if staging_cnt == 0:
        checks.append(("异常拦截", "PASS", "本次导入未产生异常暂存数据"))
    else:
        checks.append(("异常拦截", "WARN", f"md_staging 中存在 {staging_cnt} 条待治理记录"))

    overall_status = "PASS"
    for _, status, _ in checks:
        if _status_rank(status) > _status_rank(overall_status):
            overall_status = status

    lines = [f"{name}: {status} - {detail}" for name, status, detail in checks]
    report_path = resolve_output_dir(db_path) / "mdm_validation_report.md"
    report_lines_to_markdown(report_path, "主数据完整性校验报告", lines)

    finish_log_batch(
        conn,
        batch_id=batch_id,
        status="SUCCESS" if overall_status != "FAIL" else "FAILED",
        total_points=len(checks),
        ok_count=sum(1 for _, status, _ in checks if status == "PASS"),
        err_count=sum(1 for _, status, _ in checks if status == "FAIL"),
        note=f"overall={overall_status}; report={report_path.name}",
    )
    conn.close()
    return {"batch_id": batch_id, "overall_status": overall_status, "report_path": str(report_path), "checks": checks}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-path", default=str(DB_PATH))
    args = parser.parse_args()
    print(run(args.db_path))
