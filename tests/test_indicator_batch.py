"""
tests/test_indicator_batch.py
覆盖 TRD-001 指标批处理 CLI。
"""
from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path

import duckdb

REPO_ROOT = Path(__file__).resolve().parent.parent
PIPELINE_DIR = REPO_ROOT / "pipeline"
SOURCE_FILE = REPO_ROOT / "docs" / "1主数据初始化" / "测点-交易有功功率查询结果导出.xlsx"

sys.path.insert(0, str(PIPELINE_DIR))


def load_module(filename: str, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, PIPELINE_DIR / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def bootstrap(db_path: Path) -> None:
    init_mod = load_module("00_init_mdm.py", "init_mdm_for_indicator")
    init_mod.DB_PATH = db_path
    init_mod.run(reset=True)


def run_indicator_cli(args: list[str]) -> int:
    cli_mod = importlib.import_module("indicator_batch.cli")
    return cli_mod.main(args)


def test_indicator_registration_keeps_prior_versions(tmp_path):
    db_path = tmp_path / "indicator_versions.duckdb"
    bootstrap(db_path)

    persist_mod = importlib.import_module("indicator_batch.persist")
    conn = duckdb.connect(str(db_path))
    persist_mod.upsert_indicator_registration(
        conn,
        batch_id="RUN-TEST-IND-V2",
        indicator_row={
            "indicator_code": "JS-DG-TRD-001",
            "indicator_name": "交易有功功率",
            "business_domain": "TRADING",
            "indicator_category": "POWER",
            "unit": "MW",
            "unit_canonical": "MW",
            "sample_freq": "5min",
            "aggregation_method": "直采",
            "calc_mode": "DIRECT",
            "formula_desc": "IDENTITY(PRIMARY)",
            "time_granularity": "5min",
            "missing_policy": "BLOCK_IF_PRIMARY_MISSING",
            "source_system": "JIKONG",
            "owner": None,
            "status": "PLANNED",
            "version_no": "v2",
            "effective_from": "2025-01-01 00:00:00",
            "effective_to": None,
            "quality_gate_policy": "BLOCK_ON_ERROR_PASS_WARN",
        },
        formula_row={
            "formula_version_id": "FORM-TRD001-v2",
            "indicator_code": "JS-DG-TRD-001",
            "version_no": "v2",
            "calc_mode": "DIRECT",
            "formula_expr": "IDENTITY(PRIMARY)",
            "missing_policy": "BLOCK_IF_PRIMARY_MISSING",
            "quality_gate_policy": "BLOCK_ON_ERROR_PASS_WARN",
            "lineage_mode": "ONE_TO_ONE",
        },
        binding_rows=[],
    )
    versions = conn.execute(
        """
        SELECT version_no, status
          FROM cfg_indicator
         WHERE indicator_code = 'JS-DG-TRD-001'
         ORDER BY version_no
        """
    ).fetchall()
    conn.close()

    assert versions == [("v1", "ACTIVE"), ("v2", "PLANNED")]


def test_indicator_registration_refreshes_existing_version_rows_on_rerun(tmp_path):
    db_path = tmp_path / "indicator_rerun_registration.duckdb"
    bootstrap(db_path)

    persist_mod = importlib.import_module("indicator_batch.persist")
    conn = duckdb.connect(str(db_path))

    base_indicator = {
        "indicator_code": "JS-DG-TRD-001",
        "indicator_name": "交易有功功率",
        "business_domain": "TRADING",
        "indicator_category": "POWER",
        "unit": "MW",
        "unit_canonical": "MW",
        "sample_freq": "5min",
        "aggregation_method": "直采",
        "calc_mode": "DIRECT",
        "formula_desc": "IDENTITY(PRIMARY)",
        "time_granularity": "5min",
        "missing_policy": "BLOCK_IF_PRIMARY_MISSING",
        "source_system": "JIKONG",
        "owner": None,
        "status": "ACTIVE",
        "version_no": "v1",
        "effective_from": "2024-12-09 11:40:00",
        "effective_to": None,
        "quality_gate_policy": "BLOCK_ON_ERROR_PASS_WARN",
    }
    first_formula = {
        "formula_version_id": "FORM-TRD001-v1",
        "indicator_code": "JS-DG-TRD-001",
        "version_no": "v1",
        "calc_mode": "DIRECT",
        "formula_expr": "IDENTITY(PRIMARY)",
        "missing_policy": "BLOCK_IF_PRIMARY_MISSING",
        "quality_gate_policy": "BLOCK_ON_ERROR_PASS_WARN",
        "lineage_mode": "ONE_TO_ONE",
    }
    second_formula = {
        **first_formula,
        "formula_version_id": "FORM-TRD001-v1-refresh",
        "formula_expr": "IDENTITY(PRIMARY_REFRESHED)",
    }
    first_bindings = [
        {
            "binding_id": "BIND-TRD001-SPICJSCZ003",
            "indicator_code": "JS-DG-TRD-001",
            "version_no": "v1",
            "scope_type": "station",
            "scope_key": "SPICJSCZ003",
            "point_id": "PT-SPICJSCZ003-001",
            "point_role": "PRIMARY",
            "hist_table": "hist_a",
            "hist_field": "field_a",
            "rt_point_id": "rt_a",
            "source_unit": "kW",
            "canonical_unit": "MW",
            "convert_expr": "DIVIDE_BY_1000",
            "binding_priority": 1,
            "mapping_status": "CONFIRMED",
            "evidence_ref": "EV-A",
        },
        {
            "binding_id": "BIND-TRD001-SPICJSCZ012",
            "indicator_code": "JS-DG-TRD-001",
            "version_no": "v1",
            "scope_type": "station",
            "scope_key": "SPICJSCZ012",
            "point_id": "PT-SPICJSCZ012-001",
            "point_role": "PRIMARY",
            "hist_table": "hist_b",
            "hist_field": "field_b",
            "rt_point_id": "rt_b",
            "source_unit": "kW",
            "canonical_unit": "MW",
            "convert_expr": "DIVIDE_BY_1000",
            "binding_priority": 1,
            "mapping_status": "CONFIRMED",
            "evidence_ref": "EV-B",
        },
    ]
    refreshed_bindings = [
        {
            **first_bindings[0],
            "binding_id": "BIND-TRD001-SPICJSCZ003-REFRESH",
            "hist_field": "field_refresh",
            "point_id": "PT-SPICJSCZ003-001",
            "evidence_ref": "EV-REFRESH",
        }
    ]

    persist_mod.upsert_indicator_registration(
        conn,
        batch_id="RUN-TEST-IND-FIRST",
        indicator_row=base_indicator,
        formula_row=first_formula,
        binding_rows=first_bindings,
    )
    persist_mod.upsert_indicator_registration(
        conn,
        batch_id="RUN-TEST-IND-REFRESH",
        indicator_row=base_indicator,
        formula_row=second_formula,
        binding_rows=refreshed_bindings,
    )

    formula_rows = conn.execute(
        """
        SELECT formula_version_id, formula_expr, batch_id
          FROM cfg_indicator_formula_version
         WHERE indicator_code = 'JS-DG-TRD-001'
           AND version_no = 'v1'
        """
    ).fetchall()
    binding_rows = conn.execute(
        """
        SELECT binding_id, scope_key, point_id, hist_field, evidence_ref, batch_id
          FROM cfg_indicator_binding
         WHERE indicator_code = 'JS-DG-TRD-001'
           AND version_no = 'v1'
         ORDER BY scope_key
        """
    ).fetchall()
    conn.close()

    assert formula_rows == [("FORM-TRD001-v1-refresh", "IDENTITY(PRIMARY_REFRESHED)", "RUN-TEST-IND-REFRESH")]
    assert binding_rows == [
        (
            "BIND-TRD001-SPICJSCZ003-REFRESH",
            "SPICJSCZ003",
            "PT-SPICJSCZ003-001",
            "field_refresh",
            "EV-REFRESH",
            "RUN-TEST-IND-REFRESH",
        )
    ]


def test_indicator_registration_preserves_history_when_binding_is_already_referenced(tmp_path):
    db_path = tmp_path / "indicator_rerun_referenced_binding.duckdb"
    bootstrap(db_path)

    persist_mod = importlib.import_module("indicator_batch.persist")
    conn = duckdb.connect(str(db_path))

    indicator_row = {
        "indicator_code": "JS-DG-TRD-001",
        "indicator_name": "交易有功功率",
        "business_domain": "TRADING",
        "indicator_category": "POWER",
        "unit": "MW",
        "unit_canonical": "MW",
        "sample_freq": "5min",
        "aggregation_method": "直采",
        "calc_mode": "DIRECT",
        "formula_desc": "IDENTITY(PRIMARY)",
        "time_granularity": "5min",
        "missing_policy": "BLOCK_IF_PRIMARY_MISSING",
        "source_system": "JIKONG",
        "owner": None,
        "status": "ACTIVE",
        "version_no": "v1",
        "effective_from": "2024-12-09 11:40:00",
        "effective_to": None,
        "quality_gate_policy": "BLOCK_ON_ERROR_PASS_WARN",
    }
    formula_row = {
        "formula_version_id": "FORM-TRD001-v1",
        "indicator_code": "JS-DG-TRD-001",
        "version_no": "v1",
        "calc_mode": "DIRECT",
        "formula_expr": "IDENTITY(PRIMARY)",
        "missing_policy": "BLOCK_IF_PRIMARY_MISSING",
        "quality_gate_policy": "BLOCK_ON_ERROR_PASS_WARN",
        "lineage_mode": "ONE_TO_ONE",
    }
    first_binding = {
        "binding_id": "BIND-TRD001-SPICJSCZ003",
        "indicator_code": "JS-DG-TRD-001",
        "version_no": "v1",
        "scope_type": "station",
        "scope_key": "SPICJSCZ003",
        "point_id": "PT-SPICJSCZ003-001",
        "point_role": "PRIMARY",
        "hist_table": "hist_a",
        "hist_field": "field_a",
        "rt_point_id": "rt_a",
        "source_unit": "kW",
        "canonical_unit": "MW",
        "convert_expr": "DIVIDE_BY_1000",
        "binding_priority": 1,
        "mapping_status": "CONFIRMED",
        "evidence_ref": "EV-A",
    }
    refreshed_binding = {
        **first_binding,
        "binding_id": "BIND-TRD001-SPICJSCZ003-REFRESH",
        "point_id": "PT-SPICJSCZ012-001",
        "hist_field": "field_refresh",
        "evidence_ref": "EV-REFRESH",
    }

    persist_mod.upsert_indicator_registration(
        conn,
        batch_id="RUN-TEST-IND-FIRST",
        indicator_row=indicator_row,
        formula_row=formula_row,
        binding_rows=[first_binding],
    )
    conn.execute(
        """
        INSERT INTO ts_indicator_result (
            result_id, batch_id, binding_id, station_code, indicator_code,
            version_no, scope_type, scope_key, dimension_snapshot_json,
            ts, value, unit, result_status, quality_summary
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            "RES-HISTORY-001",
            "RUN-TEST-IND-FIRST",
            "BIND-TRD001-SPICJSCZ003",
            "SPICJSCZ003",
            "JS-DG-TRD-001",
            "v1",
            "station",
            "SPICJSCZ003",
            '{"station_code":"SPICJSCZ003"}',
            "2024-12-09 11:40:00",
            6.457,
            "MW",
            "SUCCESS",
            "UNCHECKED",
        ],
    )

    persist_mod.upsert_indicator_registration(
        conn,
        batch_id="RUN-TEST-IND-REFRESH",
        indicator_row=indicator_row,
        formula_row=formula_row,
        binding_rows=[refreshed_binding],
    )

    all_bindings = conn.execute(
        """
        SELECT binding_id, point_id, hist_field, evidence_ref, batch_id
          FROM cfg_indicator_binding
         WHERE indicator_code = 'JS-DG-TRD-001'
           AND version_no = 'v1'
           AND scope_key = 'SPICJSCZ003'
         ORDER BY created_at, binding_id
        """
    ).fetchall()
    latest_binding = conn.execute(
        """
        SELECT binding_id, point_id, hist_field, evidence_ref, batch_id
          FROM (
            SELECT
                binding_id, point_id, hist_field, evidence_ref, batch_id,
                ROW_NUMBER() OVER (
                    PARTITION BY scope_type, scope_key, point_role
                    ORDER BY created_at DESC, batch_id DESC, binding_id DESC
                ) AS scope_rank
              FROM cfg_indicator_binding
             WHERE indicator_code = 'JS-DG-TRD-001'
               AND version_no = 'v1'
               AND scope_key = 'SPICJSCZ003'
          ) ranked
         WHERE scope_rank = 1
        """
    ).fetchone()
    history_join = conn.execute(
        """
        SELECT COUNT(*)
          FROM ts_indicator_result r
          JOIN cfg_indicator_binding b ON b.binding_id = r.binding_id
         WHERE r.result_id = 'RES-HISTORY-001'
           AND b.point_id = 'PT-SPICJSCZ003-001'
        """
    ).fetchone()[0]
    conn.close()

    assert len(all_bindings) == 2
    assert latest_binding == (
        "BIND-TRD001-SPICJSCZ003-REFRESH",
        "PT-SPICJSCZ012-001",
        "field_refresh",
        "EV-REFRESH",
        "RUN-TEST-IND-REFRESH",
    )
    assert history_join == 1


def test_indicator_demo_task_builds_trd001_results(tmp_path):
    db_path = tmp_path / "indicator_demo.duckdb"
    output_dir = tmp_path / "output"
    bootstrap(db_path)

    rc = run_indicator_cli(
        [
            "--task",
            "demo",
            "--db-path",
            str(db_path),
            "--output-dir",
            str(output_dir),
            "--source-file",
            str(SOURCE_FILE),
        ]
    )
    assert rc == 0

    conn = duckdb.connect(str(db_path))
    binding_count = conn.execute(
        """
        SELECT COUNT(*)
          FROM cfg_indicator_binding
         WHERE indicator_code = 'JS-DG-TRD-001'
           AND version_no = 'v1'
        """
    ).fetchone()[0]
    formula_count = conn.execute(
        """
        SELECT COUNT(*)
          FROM cfg_indicator_formula_version
         WHERE indicator_code = 'JS-DG-TRD-001'
           AND version_no = 'v1'
        """
    ).fetchone()[0]
    result_count = conn.execute(
        "SELECT COUNT(*) FROM ts_indicator_result WHERE indicator_code = 'JS-DG-TRD-001'"
    ).fetchone()[0]
    lineage_count = conn.execute(
        "SELECT COUNT(*) FROM ts_indicator_lineage"
    ).fetchone()[0]
    grouped = conn.execute(
        """
        SELECT station_code, COUNT(*)
          FROM ts_indicator_result
         WHERE indicator_code = 'JS-DG-TRD-001'
         GROUP BY station_code
         ORDER BY station_code
        """
    ).fetchall()
    first_rows = conn.execute(
        """
        SELECT b.point_id, CAST(r.ts AS VARCHAR), r.value, r.unit
          FROM ts_indicator_result r
          JOIN cfg_indicator_binding b ON b.binding_id = r.binding_id
         WHERE r.indicator_code = 'JS-DG-TRD-001'
           AND r.ts = TIMESTAMP '2024-12-09 11:40:00'
         ORDER BY b.point_id
        """
    ).fetchall()
    quality_summary = conn.execute(
        """
        SELECT DISTINCT quality_summary
          FROM ts_indicator_result
         WHERE indicator_code = 'JS-DG-TRD-001'
         ORDER BY quality_summary
        """
    ).fetchall()
    conn.close()

    assert binding_count == 3
    assert formula_count == 1
    assert result_count == 1923
    assert lineage_count == 1923
    assert grouped == [
        ("SPICJSCZ003", 641),
        ("SPICJSCZ012", 641),
        ("SPICJSCZ037", 641),
    ]
    assert first_rows == [
        ("PT-SPICJSCZ003-001", "2024-12-09 11:40:00", 6.457, "MW"),
        ("PT-SPICJSCZ012-001", "2024-12-09 11:40:00", 6.62, "MW"),
        ("PT-SPICJSCZ037-001", "2024-12-09 11:40:00", 6.562, "MW"),
    ]
    assert quality_summary == [("UNCHECKED",)]
    assert (output_dir / "indicator_batch_report__demo.md").exists()
    assert (output_dir / "indicator_acceptance_report__trd001.md").exists()


def test_indicator_run_is_append_only_on_rerun(tmp_path):
    db_path = tmp_path / "indicator_rerun.duckdb"
    output_dir = tmp_path / "output"
    bootstrap(db_path)

    first_rc = run_indicator_cli(
        [
            "--task",
            "demo",
            "--db-path",
            str(db_path),
            "--output-dir",
            str(output_dir),
            "--source-file",
            str(SOURCE_FILE),
        ]
    )
    second_rc = run_indicator_cli(
        [
            "--task",
            "run",
            "--db-path",
            str(db_path),
            "--output-dir",
            str(output_dir),
            "--source-file",
            str(SOURCE_FILE),
        ]
    )

    assert first_rc == 0
    assert second_rc == 0

    conn = duckdb.connect(str(db_path))
    total_results = conn.execute(
        "SELECT COUNT(*) FROM ts_indicator_result WHERE indicator_code = 'JS-DG-TRD-001'"
    ).fetchone()[0]
    total_lineage = conn.execute(
        "SELECT COUNT(*) FROM ts_indicator_lineage"
    ).fetchone()[0]
    batch_ids = conn.execute(
        """
        SELECT batch_id
          FROM ts_indicator_result
         WHERE indicator_code = 'JS-DG-TRD-001'
         GROUP BY batch_id
         ORDER BY batch_id
        """
    ).fetchall()
    conn.close()

    assert total_results == 3846
    assert total_lineage == 3846
    assert len(batch_ids) == 2


def test_indicator_verify_rejects_unknown_explicit_batch(tmp_path):
    db_path = tmp_path / "indicator_verify_unknown.duckdb"
    output_dir = tmp_path / "output"
    bootstrap(db_path)

    rc_demo = run_indicator_cli(
        [
            "--task",
            "demo",
            "--db-path",
            str(db_path),
            "--output-dir",
            str(output_dir),
            "--source-file",
            str(SOURCE_FILE),
        ]
    )
    rc_verify = run_indicator_cli(
        [
            "--task",
            "verify",
            "--batch-id",
            "RUN-NOT-EXISTS-VERIFY",
            "--db-path",
            str(db_path),
            "--output-dir",
            str(output_dir),
            "--source-file",
            str(SOURCE_FILE),
        ]
    )

    assert rc_demo == 0
    assert rc_verify == 1


def test_indicator_verify_defaults_to_latest_successful_batch(tmp_path):
    db_path = tmp_path / "indicator_verify_latest_success.duckdb"
    output_dir = tmp_path / "output"
    bootstrap(db_path)

    rc_demo = run_indicator_cli(
        [
            "--task",
            "demo",
            "--db-path",
            str(db_path),
            "--output-dir",
            str(output_dir),
            "--source-file",
            str(SOURCE_FILE),
        ]
    )
    assert rc_demo == 0

    conn = duckdb.connect(str(db_path))
    success_batch = conn.execute(
        """
        SELECT batch_id
          FROM ts_indicator_result
         WHERE indicator_code = 'JS-DG-TRD-001'
         GROUP BY batch_id
        """
    ).fetchone()[0]
    binding_id, station_code, ts_value, value, unit = conn.execute(
        """
        SELECT binding_id, station_code, ts, value, unit
          FROM ts_indicator_result
         WHERE batch_id = ?
         ORDER BY station_code, ts
         LIMIT 1
        """,
        [success_batch],
    ).fetchone()
    conn.execute(
        """
        INSERT INTO log_batch (
            batch_id, run_id, batch_type, source_file, data_source,
            station_codes, indicator_codes, started_at, finished_at,
            status, total_points, ok_count, err_count, note
        ) VALUES (?, ?, 'INDICATOR_TASK', ?, 'INDICATOR', ?, ?, NOW(), NOW(), 'FAILED', 1, 0, 1, ?)
        """,
        [
            "RUN-TEST-FAILED-RESULT",
            "RUN-TEST-FAILED",
            "failed-result-fixture",
            station_code,
            "JS-DG-TRD-001",
            "fixture failed batch with result rows",
        ],
    )
    conn.execute(
        """
        INSERT INTO ts_indicator_result (
            result_id, batch_id, binding_id, station_code, indicator_code,
            version_no, scope_type, scope_key, dimension_snapshot_json,
            ts, value, unit, result_status, quality_summary
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            "RES-FAILED-BATCH-001",
            "RUN-TEST-FAILED-RESULT",
            binding_id,
            station_code,
            "JS-DG-TRD-001",
            "v1",
            "station",
            station_code,
            '{"station_code":"%s"}' % station_code,
            ts_value,
            value,
            unit,
            "FAILED",
            "WARN",
        ],
    )
    conn.close()

    rc_verify = run_indicator_cli(
        [
            "--task",
            "verify",
            "--db-path",
            str(db_path),
            "--output-dir",
            str(output_dir),
            "--source-file",
            str(SOURCE_FILE),
        ]
    )
    assert rc_verify == 0

    report_text = (output_dir / "indicator_acceptance_report__trd001.md").read_text(encoding="utf-8")
    assert success_batch in report_text
    assert "RUN-TEST-FAILED-RESULT" not in report_text


def test_indicator_run_blocks_on_quality_error(tmp_path):
    db_path = tmp_path / "indicator_quality.duckdb"
    output_dir = tmp_path / "output"
    bootstrap(db_path)

    hist_mod = load_module("01_load_historical.py", "historical_for_indicator")
    hist_mod.run(db_path)

    conn = duckdb.connect(str(db_path))
    station_code, point_id, ts_value, raw_value = conn.execute(
        """
        SELECT station_code, point_id, ts, value
          FROM ts_raw_value
         WHERE indicator_code = 'JS-DG-TRD-001'
         ORDER BY station_code, point_id, ts
         LIMIT 1
        """
    ).fetchone()
    conn.execute(
        """
        INSERT INTO ts_quality_result (
            check_id, batch_id, station_code, indicator_code, point_id,
            ts, check_rule, check_result, check_detail, raw_value
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            "QC-TRD001-BLOCK-001",
            "RUN-TEST-QC",
            station_code,
            "JS-DG-TRD-001",
            point_id,
            ts_value,
            "NULL_CHECK",
            "ERROR",
            "forced failure for test",
            raw_value,
        ],
    )
    conn.close()

    rc = run_indicator_cli(
        [
            "--task",
            "run",
            "--db-path",
            str(db_path),
            "--output-dir",
            str(output_dir),
            "--source-file",
            str(SOURCE_FILE),
        ]
    )
    assert rc == 1

    conn = duckdb.connect(str(db_path))
    result_count = conn.execute("SELECT COUNT(*) FROM ts_indicator_result").fetchone()[0]
    failed_batches = conn.execute(
        """
        SELECT COUNT(*)
          FROM log_batch
         WHERE batch_type = 'INDICATOR_TASK'
           AND status = 'FAILED'
        """
    ).fetchone()[0]
    conn.close()

    assert result_count == 0
    assert failed_batches == 1


def test_indicator_compute_uses_latest_successful_raw_batch_per_point_ts(tmp_path):
    db_path = tmp_path / "indicator_raw_resolution.duckdb"
    output_dir = tmp_path / "output"
    bootstrap(db_path)

    hist_mod = load_module("01_load_historical.py", "historical_for_indicator_resolution")
    hist_mod.run(db_path)

    conn = duckdb.connect(str(db_path))
    point_id, station_code, ts_value, hist_table, hist_field = conn.execute(
        """
        SELECT point_id, station_code, ts, hist_table, hist_field
          FROM ts_raw_value
         WHERE indicator_code = 'JS-DG-TRD-001'
         ORDER BY station_code, point_id, ts
         LIMIT 1
        """
    ).fetchone()
    conn.execute(
        """
        INSERT INTO log_batch (
            batch_id, run_id, batch_type, source_file, data_source,
            station_codes, indicator_codes, started_at, finished_at,
            status, total_points, ok_count, err_count, note
        ) VALUES (?, ?, 'HIST_LOAD', ?, 'HIST', ?, ?, NOW(), NOW(), 'SUCCESS', 1, 1, 0, ?)
        """,
        [
            "RUN-TEST-HIST-DUP",
            "RUN-TEST-HIST",
            "duplicate-raw-fixture",
            station_code,
            "JS-DG-TRD-001",
            "fixture duplicate raw row",
        ],
    )
    conn.execute(
        """
        INSERT INTO ts_raw_value (
            id, station_code, indicator_code, point_id, hist_table, hist_field,
            ts, value, unit, value_type, data_source, quality_flag, batch_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            "HIST-DUP-RAW-001",
            station_code,
            "JS-DG-TRD-001",
            point_id,
            hist_table,
            hist_field,
            ts_value,
            9.999,
            "MW",
            "RAW",
            "HIST",
            None,
            "RUN-TEST-HIST-DUP",
        ],
    )
    conn.close()

    rc = run_indicator_cli(
        [
            "--task",
            "run",
            "--db-path",
            str(db_path),
            "--output-dir",
            str(output_dir),
            "--source-file",
            str(SOURCE_FILE),
        ]
    )
    assert rc == 0

    conn = duckdb.connect(str(db_path))
    latest_batch = conn.execute(
        """
        SELECT batch_id
          FROM ts_indicator_result
         WHERE indicator_code = 'JS-DG-TRD-001'
         GROUP BY batch_id
         ORDER BY MAX(created_at) DESC
         LIMIT 1
        """
    ).fetchone()[0]
    result_value = conn.execute(
        """
        SELECT value
          FROM ts_indicator_result r
          JOIN cfg_indicator_binding b ON b.binding_id = r.binding_id
         WHERE r.batch_id = ?
           AND b.point_id = ?
           AND r.ts = ?
        """,
        [latest_batch, point_id, ts_value],
    ).fetchone()[0]
    source_batch_id = conn.execute(
        """
        SELECT source_batch_id
          FROM ts_indicator_lineage l
          JOIN ts_indicator_result r ON r.result_id = l.result_id
          JOIN cfg_indicator_binding b ON b.binding_id = r.binding_id
         WHERE r.batch_id = ?
           AND b.point_id = ?
           AND r.ts = ?
        """,
        [latest_batch, point_id, ts_value],
    ).fetchone()[0]
    result_count = conn.execute(
        "SELECT COUNT(*) FROM ts_indicator_result WHERE batch_id = ?",
        [latest_batch],
    ).fetchone()[0]
    conn.close()

    assert result_value == 9.999
    assert source_batch_id == "RUN-TEST-HIST-DUP"
    assert result_count == 1923
