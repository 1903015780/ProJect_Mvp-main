"""
tests/test_init_mdm.py
测试 pipeline/00_init_mdm.py 的关键路径。
运行：pytest tests/test_init_mdm.py -v
"""
import os
import sys
import tempfile
import duckdb
import pytest
from pathlib import Path

# 让 pipeline 模块可被导入
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import importlib.util

# 动态导入，避免模块顶层立即连库
def load_init_mdm():
    spec = importlib.util.spec_from_file_location(
        "init_mdm",
        Path(__file__).resolve().parent.parent / "pipeline" / "00_init_mdm.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def tmp_db(tmp_path, monkeypatch):
    """每个测试用独立的临时 DuckDB 文件。"""
    db_file = tmp_path / "test.duckdb"
    mod = load_init_mdm()
    monkeypatch.setattr(mod, "DB_PATH", db_file)
    return mod, db_file


def test_reset_creates_base_tables(tmp_db):
    """--reset 后必须创建全部基础表。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    tables = {row[0] for row in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
    ).fetchall()}
    conn.close()
    expected_base = {
        "dict_code", "md_unit", "md_station", "md_site_phase",
        "md_equipment", "code_sequence", "fault_recorder_relation",
        "md_staging", "md_change_log", "cfg_indicator",
        "cfg_indicator_binding", "cfg_indicator_formula_version",
        "std_point_catalog", "std_point_evidence",
        "ts_raw_value", "ts_quality_result",
        "ts_indicator_result", "ts_indicator_lineage",
        "log_batch",
    }
    assert expected_base <= tables, f"缺失基础表：{expected_base - tables}"


def test_idempotent_second_run(tmp_db):
    """连续运行两次，md_station 行数不变（INSERT OR REPLACE 幂等）。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    mod.run(reset=False)
    conn = duckdb.connect(str(db_file))
    count = conn.execute("SELECT COUNT(*) FROM md_station").fetchone()[0]
    conn.close()
    assert count == 3, f"期望 3 条场站，实际 {count} 条"


def test_log_batch_written_with_correct_total_points(tmp_db):
    """log_batch 写入一条 MDM 批次，total_points 等于实际主数据行数。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    row = conn.execute(
        "SELECT total_points, ok_count, status FROM log_batch WHERE batch_type='MDM'"
    ).fetchone()
    conn.close()
    assert row is not None, "log_batch 中无 MDM 记录"
    total_points, ok_count, status = row
    # 3 units + 3 stations + 3 phases + 7 points = 16 rows
    assert total_points == 16, f"期望 total_points=16，实际 {total_points}"
    assert ok_count == 16
    assert status == "SUCCESS"


def test_station_count(tmp_db):
    """md_station 必须有 3 条试点场站记录。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    count = conn.execute("SELECT COUNT(*) FROM md_station").fetchone()[0]
    codes = {r[0] for r in conn.execute("SELECT station_code FROM md_station").fetchall()}
    conn.close()
    assert count == 3
    assert codes == {"SPICJSCZ003", "SPICJSCZ012", "SPICJSCZ037"}


def test_unit_and_phase_seed_count(tmp_db):
    """md_unit / md_site_phase 必须各有 3 条试点记录。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    unit_count = conn.execute("SELECT COUNT(*) FROM md_unit").fetchone()[0]
    phase_count = conn.execute("SELECT COUNT(*) FROM md_site_phase").fetchone()[0]
    conn.close()
    assert unit_count == 3
    assert phase_count == 3


def test_station_dual_code_columns_seeded(tmp_db):
    """场站应同时带 station_code 与 md_code/site_code。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    rows = conn.execute(
        "SELECT station_code, md_code, site_code FROM md_station ORDER BY station_code"
    ).fetchall()
    conn.close()
    assert rows == [
        ("SPICJSCZ003", "30000241", "30000241"),
        ("SPICJSCZ012", "30000232", "30000232"),
        ("SPICJSCZ037", "40000798", "40000798"),
    ]


def test_verified_trd001_points(tmp_db):
    """TRD-001 的 3 个测点必须 is_verified=TRUE，value_max 在 MW 合理范围内（<=500 MW）。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    rows = conn.execute(
        "SELECT point_id, value_max, is_verified "
        "FROM std_point_catalog WHERE indicator_code='JS-DG-TRD-001'"
    ).fetchall()
    conn.close()
    assert len(rows) == 3, f"期望 3 个 TRD-001 测点，实际 {len(rows)} 个"
    for pid, vmax, verified in rows:
        assert verified is True, f"{pid}: is_verified 应为 TRUE"
        assert vmax is not None and vmax <= 500, (
            f"{pid}: value_max={vmax} MW 超出合理范围（应 ≤ 500 MW）"
        )


def test_cfg_indicator_supports_versioned_runtime_fields(tmp_db):
    """cfg_indicator 应具备 v1 指标运行所需字段，并种入 TRD-001 的当前版本。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    schema_rows = conn.execute("DESCRIBE cfg_indicator").fetchall()
    trd001 = conn.execute(
        """
        SELECT business_domain, calc_mode, unit_canonical, status, version_no, quality_gate_policy
          FROM cfg_indicator
         WHERE indicator_code = 'JS-DG-TRD-001'
        """
    ).fetchone()
    conn.close()

    columns = {row[0] for row in schema_rows}
    assert {
        "business_domain",
        "calc_mode",
        "unit_canonical",
        "status",
        "version_no",
        "effective_from",
        "effective_to",
        "quality_gate_policy",
        "created_at",
    } <= columns
    assert trd001 == ("TRADING", "DIRECT", "MW", "ACTIVE", "v1", "BLOCK_ON_ERROR_PASS_WARN")


def test_trd001_points_match_verified_evidence_fields(tmp_db):
    """TRD-001 三个测点应与证据链结果表中的核心字段一致。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    rows = conn.execute(
        """
        SELECT point_id, hist_table, hist_field, rt_point_id,
               device_name, signal_name, rdf_id, local_point_no
          FROM std_point_catalog
         WHERE indicator_code='JS-DG-TRD-001'
         ORDER BY point_id
        """
    ).fetchall()
    conn.close()
    assert rows == [
        (
            "PT-SPICJSCZ003-001",
            "yc_hs_000364",
            "cur_022",
            "122723132795914622",
            "#1主变220千伏测控",
            "#1主变220千伏测控_测量_线路1测量有功功率",
            "YC03071132710010",
            "155",
        ),
        (
            "PT-SPICJSCZ012-001",
            "yc_hs_000433",
            "cur_037",
            "122723132795563660",
            "H7海上风电场风机 H7海上风电场/220.220kV翔蓬26S4线",
            "220kV翔蓬26S4线有功功率P/值",
            "YC03072182680010",
            None,
        ),
        (
            "PT-SPICJSCZ037-001",
            "yc_hs_003145",
            "cur_053",
            "122723132795673808",
            "出线柜",
            "出线柜P",
            "YC03070805150010",
            "38",
        ),
    ]


def test_ts_raw_value_schema_matches_hist_contract(tmp_db):
    """历史导入依赖的 ts_raw_value 字段契约必须存在且 quality_flag 默认留空。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    schema_rows = conn.execute("DESCRIBE ts_raw_value").fetchall()
    conn.close()
    schema = {row[0]: {"type": row[1], "null": row[2], "default": row[4]} for row in schema_rows}

    assert schema["point_id"]["null"] == "NO"
    assert schema["indicator_code"]["null"] == "NO"
    assert schema["unit"]["type"] == "VARCHAR"
    assert schema["data_source"]["type"] == "VARCHAR"
    assert schema["created_at"]["type"] == "TIMESTAMP"
    assert schema["quality_flag"]["default"] is None


def test_md_unit_table_exists_and_unique_md_code(tmp_db):
    """md_unit 表存在，md_code 有唯一约束（重复插入应报错）。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    # 验证表存在
    tables = {r[0] for r in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
    ).fetchall()}
    assert "md_unit" in tables
    # 验证 UNIQUE(md_code)：重复插入应抛异常
    conn.execute(
        """
        INSERT INTO md_unit (md_id, md_code, unit_full_name, batch_id)
        VALUES (999999001, 'U0001', '测试单位', 'RUN-TEST')
        """
    )
    with pytest.raises(Exception):
        conn.execute(
            """
            INSERT INTO md_unit (md_id, md_code, unit_full_name, batch_id)
            VALUES (999999002, 'U0001', '重复单位', 'RUN-TEST')
            """
        )
    conn.close()


def test_md_unit_has_timestamps(tmp_db):
    """md_unit 必须有 created_at 和 updated_at 列，且插入后非 NULL。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    conn.execute(
        """
        INSERT INTO md_unit (md_id, md_code, unit_full_name, batch_id)
        VALUES (999999001, 'U0001', '测试单位', 'RUN-TEST')
        """
    )
    row = conn.execute("SELECT created_at, updated_at FROM md_unit WHERE md_code='U0001'").fetchone()
    conn.close()
    assert row is not None
    assert row[0] is not None, "created_at 不应为 NULL"
    assert row[1] is not None, "updated_at 不应为 NULL"


def test_md_site_phase_table_exists_and_unique_md_code(tmp_db):
    """md_site_phase 表存在，md_code 有唯一约束。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    tables = {r[0] for r in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
    ).fetchall()}
    assert "md_site_phase" in tables
    conn.execute(
        """
        INSERT INTO md_site_phase (
            md_id, md_code, parent_md_code, entity_type, station_code, site_code,
            unit_code, phase_no, phase_name, batch_id
        ) VALUES (999999001, 'PTEST001', '30000241', 'P', 'SPICJSCZ003', '30000241',
                  '105104', 'P1', '一期', 'RUN-TEST')
        """
    )
    with pytest.raises(Exception):
        conn.execute(
            """
            INSERT INTO md_site_phase (
                md_id, md_code, parent_md_code, entity_type, station_code, site_code,
                unit_code, phase_no, phase_name, batch_id
            ) VALUES (999999002, 'PTEST001', '30000241', 'P', 'SPICJSCZ003', '30000241',
                      '105104', 'P1', '一期', 'RUN-TEST')
            """
        )
    conn.close()


def test_auxiliary_tables_exist(tmp_db):
    """code_sequence / fault_recorder_relation / md_staging 三张辅助表存在。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    tables = {r[0] for r in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
    ).fetchall()}
    conn.close()
    for t in ("code_sequence", "fault_recorder_relation", "md_staging"):
        assert t in tables, f"辅助表缺失：{t}"


def test_mapping_status_values_in_dict(tmp_db):
    """std_point_catalog.mapping_status 与 std_point_evidence.verdict 取值
    必须 ⊆ dict_code.MAP_STATUS（防 enum drift）。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    dict_vals = {r[0] for r in conn.execute(
        "SELECT dict_code FROM dict_code WHERE dict_type='MAP_STATUS'"
    ).fetchall()}
    catalog_vals = {r[0] for r in conn.execute(
        "SELECT DISTINCT mapping_status FROM std_point_catalog WHERE mapping_status IS NOT NULL"
    ).fetchall()}
    evidence_vals = {r[0] for r in conn.execute(
        "SELECT DISTINCT verdict FROM std_point_evidence WHERE verdict IS NOT NULL"
    ).fetchall()}
    conn.close()
    assert catalog_vals <= dict_vals, f"catalog 越界：{catalog_vals - dict_vals}"
    assert evidence_vals <= dict_vals, f"evidence 越界：{evidence_vals - dict_vals}"


def test_evidence_layer_and_confidence_in_dict(tmp_db):
    """std_point_evidence.layer / confidence 取值必须 ⊆ 对应字典。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    layer_dict = {r[0] for r in conn.execute(
        "SELECT dict_code FROM dict_code WHERE dict_type='EVIDENCE_LAYER'"
    ).fetchall()}
    conf_dict = {r[0] for r in conn.execute(
        "SELECT dict_code FROM dict_code WHERE dict_type='CONFIDENCE'"
    ).fetchall()}
    layer_vals = {r[0] for r in conn.execute(
        "SELECT DISTINCT layer FROM std_point_evidence WHERE layer IS NOT NULL"
    ).fetchall()}
    conf_vals = {r[0] for r in conn.execute(
        "SELECT DISTINCT confidence FROM std_point_evidence WHERE confidence IS NOT NULL"
    ).fetchall()}
    conn.close()
    assert layer_vals <= layer_dict, f"layer 越界：{layer_vals - layer_dict}"
    assert conf_vals <= conf_dict, f"confidence 越界：{conf_vals - conf_dict}"


def test_code_sequence_has_batch_id(tmp_db):
    """code_sequence 必须有 batch_id 列（CLAUDE.md 规范）。"""
    mod, db_file = tmp_db
    mod.run(reset=True)
    conn = duckdb.connect(str(db_file))
    cols = {r[0] for r in conn.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name='code_sequence' AND table_schema='main'"
    ).fetchall()}
    conn.close()
    assert "batch_id" in cols, "code_sequence 缺少 batch_id 列"
