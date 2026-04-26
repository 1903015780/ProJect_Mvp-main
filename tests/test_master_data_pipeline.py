"""
tests/test_master_data_pipeline.py
覆盖 10/11/12 号主数据脚本。
"""
from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

import duckdb
from openpyxl import load_workbook

PIPELINE_DIR = Path(__file__).resolve().parent.parent / "pipeline"
sys.path.insert(0, str(PIPELINE_DIR))


def load_module(filename: str, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, PIPELINE_DIR / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def prepare_workbook(tmp_path: Path) -> Path:
    source = Path(__file__).resolve().parent.parent / "docs" / "1主数据初始化" / "主数据-楼王海翔大有主数据.xlsx"
    target = tmp_path / source.name
    shutil.copy2(source, target)
    return target


def prepare_db(tmp_path: Path) -> Path:
    return tmp_path / "test_mdm.duckdb"


def bootstrap(db_path: Path):
    init_mod = load_module("00_init_mdm.py", "init_mdm_for_master")
    init_mod.DB_PATH = db_path
    init_mod.run(reset=True)


def test_org_import_normalizes_station_dict_values(tmp_path):
    db_path = prepare_db(tmp_path)
    workbook = prepare_workbook(tmp_path)
    bootstrap(db_path)

    org_mod = load_module("10_load_master_org.py", "load_master_org")
    org_mod.WORKBOOK_PATH = workbook
    result = org_mod.run(db_path)

    conn = duckdb.connect(str(db_path))
    rows = conn.execute(
        """
        SELECT station_code, project_phase, asset_status, station_type
          FROM md_station
         ORDER BY station_code
        """
    ).fetchall()
    conn.close()

    assert result["staged"] == 0
    assert rows == [
        ("SPICJSCZ003", "IN_WARRANTY", "PRODUCTION", "WIND"),
        ("SPICJSCZ012", "IN_WARRANTY", "PRODUCTION", "WIND"),
        ("SPICJSCZ037", "OUT_OF_WARRANTY", "PRODUCTION", "PV"),
    ]


def test_equipment_import_loads_all_rows_and_relations(tmp_path):
    db_path = prepare_db(tmp_path)
    workbook = prepare_workbook(tmp_path)
    bootstrap(db_path)

    org_mod = load_module("10_load_master_org.py", "load_master_org_counts")
    org_mod.WORKBOOK_PATH = workbook
    org_mod.run(db_path)

    equip_mod = load_module("11_load_master_equipment.py", "load_master_equipment")
    equip_mod.WORKBOOK_PATH = workbook
    result = equip_mod.run(db_path)

    conn = duckdb.connect(str(db_path))
    equip_count = conn.execute("SELECT COUNT(*) FROM md_equipment").fetchone()[0]
    relation_count = conn.execute("SELECT COUNT(*) FROM fault_recorder_relation").fetchone()[0]
    staging_count = conn.execute("SELECT COUNT(*) FROM md_staging").fetchone()[0]
    cooling_values = {r[0] for r in conn.execute("SELECT DISTINCT cooling_type FROM md_equipment WHERE cooling_type IS NOT NULL").fetchall()}
    inverter_values = {r[0] for r in conn.execute("SELECT DISTINCT inverter_type FROM md_equipment WHERE inverter_type IS NOT NULL").fetchall()}
    auto_sys_values = {r[0] for r in conn.execute("SELECT DISTINCT auto_sys_type FROM md_equipment WHERE auto_sys_type IS NOT NULL").fetchall()}
    conn.close()

    assert result["staged"] == 0
    assert equip_count == 527
    assert relation_count == 40
    assert staging_count == 0
    assert {"AN_AF", "KFAF", "WATER_COOLED", "OIL_IMMERSED"} <= cooling_values
    assert inverter_values == {"CENTRAL"}
    assert {"AGC_AVC", "SVG_MONITOR", "PV_MONITOR"} <= auto_sys_values


def test_fault_recorder_relations_resolve_aliases_but_keep_true_unknowns(tmp_path):
    db_path = prepare_db(tmp_path)
    workbook = prepare_workbook(tmp_path)
    bootstrap(db_path)

    org_mod = load_module("10_load_master_org.py", "load_master_org_relations")
    equip_mod = load_module("11_load_master_equipment.py", "load_master_equipment_relations")
    org_mod.WORKBOOK_PATH = workbook
    equip_mod.WORKBOOK_PATH = workbook
    org_mod.run(db_path)
    equip_mod.run(db_path)

    conn = duckdb.connect(str(db_path))
    unresolved = conn.execute(
        """
        SELECT fault_recorder_id, related_raw_text
          FROM fault_recorder_relation
         WHERE related_md_code IS NULL
         ORDER BY fault_recorder_id, relation_seq
        """
    ).fetchall()
    alias_resolved = conn.execute(
        """
        SELECT related_md_code
          FROM fault_recorder_relation
         WHERE related_raw_text IS NULL
           AND fault_recorder_id = 'FR00010010001'
         ORDER BY relation_seq
        """
    ).fetchall()
    conn.close()

    assert unresolved == [
        ("FR00010010002", "海翔26S7线"),
        ("FR00010010002", "海翔26S7线"),
        ("FR00020010001", "#1站用变"),
        ("FR00030010001", "35kV I段母线"),
        ("FR00030010001", "#1接地场变"),
    ]
    assert alias_resolved == [
        ("FD0001001010001",),
        ("TR00010010003",),
        ("TR00010010010",),
        ("TR00010010012",),
        ("FD0001001010020",),
        ("TR00010010014",),
        ("SV00010010001",),
        ("SV00010010002",),
        ("TR00010010008",),
        ("TR00010010009",),
    ]


def test_validation_generates_report(tmp_path):
    db_path = prepare_db(tmp_path)
    workbook = prepare_workbook(tmp_path)
    bootstrap(db_path)

    org_mod = load_module("10_load_master_org.py", "load_master_org_validate")
    equip_mod = load_module("11_load_master_equipment.py", "load_master_equipment_validate")
    validate_mod = load_module("12_validate_master_data.py", "validate_master_data")
    org_mod.WORKBOOK_PATH = workbook
    equip_mod.WORKBOOK_PATH = workbook
    validate_mod.WORKBOOK_PATH = workbook

    org_mod.run(db_path)
    equip_mod.run(db_path)
    result = validate_mod.run(db_path)

    report_path = Path(result["report_path"])
    assert report_path.exists()
    assert result["overall_status"] in {"PASS", "WARN"}
    report = report_path.read_text(encoding="utf-8")
    assert "风机关系校验: PASS" in report
    assert "多值关系拆分:" in report
    assert "空 Sheet 提示: WARN" in report
    assert "12-交流汇流箱信息" in report


def test_rename_reimport_keeps_md_id_and_md_code_stable(tmp_path):
    db_path = prepare_db(tmp_path)
    workbook = prepare_workbook(tmp_path)
    bootstrap(db_path)

    org_mod = load_module("10_load_master_org.py", "load_master_org_rename")
    equip_mod = load_module("11_load_master_equipment.py", "load_master_equipment_rename")
    org_mod.WORKBOOK_PATH = workbook
    equip_mod.WORKBOOK_PATH = workbook
    org_mod.run(db_path)
    equip_mod.run(db_path)

    conn = duckdb.connect(str(db_path))
    before = conn.execute(
        "SELECT md_id, md_code, equip_name FROM md_equipment WHERE md_code = 'WT0001001010001'"
    ).fetchone()
    conn.close()

    wb = load_workbook(workbook)
    ws = wb["8-风机信息 "]
    ws["A3"] = "海翔如海风电H7-01-改名"
    wb.save(workbook)

    equip_mod.WORKBOOK_PATH = workbook
    equip_mod.run(db_path)

    conn = duckdb.connect(str(db_path))
    after = conn.execute(
        "SELECT md_id, md_code, equip_name FROM md_equipment WHERE md_code = 'WT0001001010001'"
    ).fetchone()
    conn.close()

    assert before[0] == after[0]
    assert before[1] == after[1]
    assert after[2] == "海翔如海风电H7-01-改名"


def test_historical_import_writes_three_trd001_series_in_mw(tmp_path):
    db_path = prepare_db(tmp_path)
    bootstrap(db_path)

    hist_mod = load_module("01_load_historical.py", "load_historical")
    result = hist_mod.run(db_path)

    conn = duckdb.connect(str(db_path))
    count = conn.execute("SELECT COUNT(*) FROM ts_raw_value").fetchone()[0]
    grouped = conn.execute(
        """
        SELECT station_code, COUNT(*), CAST(MIN(ts) AS VARCHAR), CAST(MAX(ts) AS VARCHAR)
          FROM ts_raw_value
         GROUP BY station_code
         ORDER BY station_code
        """
    ).fetchall()
    first_rows = conn.execute(
        """
        SELECT point_id, CAST(ts AS VARCHAR), value, unit, data_source, value_type, quality_flag
          FROM ts_raw_value
         WHERE ts = TIMESTAMP '2024-12-09 11:40:00'
         ORDER BY point_id
        """
    ).fetchall()
    conn.close()

    assert result["rows_written"] == 1923
    assert count == 1923
    assert grouped == [
        ("SPICJSCZ003", 641, "2024-12-09 11:40:00", "2024-12-11 17:00:00"),
        ("SPICJSCZ012", 641, "2024-12-09 11:40:00", "2024-12-11 17:00:00"),
        ("SPICJSCZ037", 641, "2024-12-09 11:40:00", "2024-12-11 17:00:00"),
    ]
    assert first_rows == [
        ("PT-SPICJSCZ003-001", "2024-12-09 11:40:00", 6.457, "MW", "HIST", "RAW", None),
        ("PT-SPICJSCZ012-001", "2024-12-09 11:40:00", 6.62, "MW", "HIST", "RAW", None),
        ("PT-SPICJSCZ037-001", "2024-12-09 11:40:00", 6.562, "MW", "HIST", "RAW", None),
    ]


def test_historical_import_is_idempotent_on_rerun(tmp_path):
    db_path = prepare_db(tmp_path)
    bootstrap(db_path)

    hist_mod = load_module("01_load_historical.py", "load_historical_rerun")
    hist_mod.run(db_path)
    hist_mod.run(db_path)

    conn = duckdb.connect(str(db_path))
    count = conn.execute("SELECT COUNT(*) FROM ts_raw_value").fetchone()[0]
    batch_count = conn.execute("SELECT COUNT(DISTINCT batch_id) FROM ts_raw_value").fetchone()[0]
    latest_batch_type = conn.execute(
        "SELECT batch_type FROM log_batch ORDER BY started_at DESC LIMIT 1"
    ).fetchone()[0]
    conn.close()

    assert count == 1923
    assert batch_count == 1
    assert latest_batch_type == "HIST_LOAD"
