"""TRD-001 指标批处理服务。"""
from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb

from .persist import (
    finish_batch,
    insert_results,
    start_batch,
    upsert_batch_result,
    upsert_indicator_registration,
)
from .report import render_acceptance_report, render_batch_report

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = PROJECT_ROOT / "data" / "db" / "local.duckdb"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
DEFAULT_SOURCE_FILE = PROJECT_ROOT / "docs" / "1主数据初始化" / "测点-交易有功功率查询结果导出.xlsx"

INDICATOR_CODE = "JS-DG-TRD-001"
DERIVED_INDICATOR_CODE = "JS-DG-TRD-001-H1"
VERSION_NO = "v1"
PILOT_STATIONS = ("SPICJSCZ003", "SPICJSCZ012", "SPICJSCZ037")
DERIVED_TOTAL_SCOPE_KEY = "TRD001_H1_TOTAL"
DERIVED_WINDOW_START = datetime(2024, 12, 9, 12, 0, 0)
DERIVED_WINDOW_END = datetime(2024, 12, 9, 13, 0, 0)
EXPECTED_BINDINGS = {
    "SPICJSCZ003": {
        "binding_id": "BIND-TRD001-SPICJSCZ003",
        "point_id": "PT-SPICJSCZ003-001",
        "evidence_ref": "EV-PT-SPICJSCZ003-001-1",
    },
    "SPICJSCZ012": {
        "binding_id": "BIND-TRD001-SPICJSCZ012",
        "point_id": "PT-SPICJSCZ012-001",
        "evidence_ref": "EV-PT-SPICJSCZ012-001-1",
    },
    "SPICJSCZ037": {
        "binding_id": "BIND-TRD001-SPICJSCZ037",
        "point_id": "PT-SPICJSCZ037-001",
        "evidence_ref": "EV-PT-SPICJSCZ037-001-1",
    },
}
DERIVED_EXPECTED_BINDINGS = {
    "SPICJSCZ003": {
        "binding_id": "BIND-TRD001H1-SPICJSCZ003",
        "source_binding_id": EXPECTED_BINDINGS["SPICJSCZ003"]["binding_id"],
        "point_id": EXPECTED_BINDINGS["SPICJSCZ003"]["point_id"],
    },
    "SPICJSCZ012": {
        "binding_id": "BIND-TRD001H1-SPICJSCZ012",
        "source_binding_id": EXPECTED_BINDINGS["SPICJSCZ012"]["binding_id"],
        "point_id": EXPECTED_BINDINGS["SPICJSCZ012"]["point_id"],
    },
    "SPICJSCZ037": {
        "binding_id": "BIND-TRD001H1-SPICJSCZ037",
        "source_binding_id": EXPECTED_BINDINGS["SPICJSCZ037"]["binding_id"],
        "point_id": EXPECTED_BINDINGS["SPICJSCZ037"]["point_id"],
    },
}
DERIVED_TOTAL_BINDING = {
    "binding_id": "BIND-TRD001H1-TOTAL",
    "scope_type": "portfolio_total",
    "scope_key": DERIVED_TOTAL_SCOPE_KEY,
}


@dataclass
class IndicatorBatchError(Exception):
    code: str
    message: str
    fix: str

    def __str__(self) -> str:
        return f"{self.code}: {self.message} | fix: {self.fix}"


def connect_db(db_path: Path | str = DEFAULT_DB) -> duckdb.DuckDBPyConnection:
    try:
        return duckdb.connect(str(db_path))
    except (duckdb.Error, OSError) as exc:
        raise IndicatorBatchError(
            "IND-DB-OPEN-FAILED",
            f"无法打开 DuckDB 数据库: {db_path} ({exc})",
            "确认没有其他进程占用数据库文件；必要时关闭占用进程后重试，或通过 --db-path 指向新的数据库文件。",
        ) from exc


def parse_dt(value: str | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromisoformat(value)


def task_indicator_code(task_name: str) -> str:
    return DERIVED_INDICATOR_CODE if task_name == "demo_h1" else INDICATOR_CODE


def task_indicator_slug(task_name: str) -> str:
    return task_indicator_code(task_name).lower().replace("-", "_")


def next_batch_identity(conn: duckdb.DuckDBPyConnection, step: str) -> tuple[str, str]:
    run_id = f"RUN-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    candidate = f"{run_id}-{step}"
    idx = 1
    while conn.execute("SELECT 1 FROM log_batch WHERE batch_id = ?", [candidate]).fetchone():
        idx += 1
        candidate = f"{run_id}-{step}-{idx}"
    return run_id, candidate


def summarize_result_batch(
    conn: duckdb.DuckDBPyConnection,
    *,
    indicator_code: str,
    result_batch_id: str | None,
) -> dict[str, Any]:
    if not result_batch_id:
        return {
            "result_batch_id": None,
            "result_row_count": 0,
            "result_station_count": 0,
            "lineage_row_count": 0,
            "result_min_ts": None,
            "result_max_ts": None,
            "result_unit": None,
            "result_status_summary": None,
        }

    row = conn.execute(
        """
        SELECT
            COUNT(*) AS result_row_count,
            COUNT(DISTINCT station_code) AS result_station_count,
            MIN(ts) AS result_min_ts,
            MAX(ts) AS result_max_ts,
            MIN(unit) AS result_unit,
            MIN(result_status) AS result_status_summary
        FROM ts_indicator_result
        WHERE indicator_code = ?
          AND batch_id = ?
        """,
        [indicator_code, result_batch_id],
    ).fetchone()
    lineage_row_count = conn.execute(
        """
        SELECT COUNT(*)
        FROM ts_indicator_lineage l
        JOIN ts_indicator_result r
          ON r.result_id = l.result_id
        WHERE r.indicator_code = ?
          AND r.batch_id = ?
        """,
        [indicator_code, result_batch_id],
    ).fetchone()[0]
    return {
        "result_batch_id": result_batch_id,
        "result_row_count": row[0],
        "result_station_count": row[1],
        "lineage_row_count": lineage_row_count,
        "result_min_ts": row[2],
        "result_max_ts": row[3],
        "result_unit": row[4],
        "result_status_summary": row[5],
    }


def doctor(
    *,
    db_path: Path | str = DEFAULT_DB,
    config_path: Path | None = None,
    source_file: Path | str = DEFAULT_SOURCE_FILE,
) -> list[dict[str, str]]:
    checks: list[dict[str, str]] = []
    db = Path(db_path)
    checks.append(_check("db_file", "OK" if db.exists() else "FAIL", str(db), "运行 python pipeline/00_init_mdm.py --reset"))
    if config_path is not None:
        cfg = Path(config_path)
        checks.append(_check("config", "OK" if cfg.exists() else "FAIL", str(cfg), "确认 config/indicator_tasks.yaml 已创建"))
    src = Path(source_file)
    checks.append(_check("sample_xlsx", "OK" if src.exists() else "FAIL", str(src), "确认 TRD-001 样例文件存在"))

    if not db.exists():
        return checks

    try:
        conn = connect_db(db)
    except IndicatorBatchError as exc:
        checks.append(_check("db_connect", "FAIL", exc.message, exc.fix))
        return checks
    try:
        required = {
            "cfg_indicator",
            "cfg_indicator_binding",
            "cfg_indicator_formula_version",
            "std_point_catalog",
            "ts_raw_value",
            "ts_indicator_result",
            "ts_indicator_lineage",
            "log_batch",
        }
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='main'"
            ).fetchall()
        }
        missing = sorted(required - tables)
        checks.append(
            _check(
                "schema_tables",
                "OK" if not missing else "FAIL",
                "all required tables present" if not missing else f"missing={missing}",
                "重新运行 python pipeline/00_init_mdm.py --reset",
            )
        )

        mapping_count = conn.execute(
            """
            SELECT COUNT(*)
              FROM std_point_catalog
             WHERE indicator_code = ?
               AND station_code IN (?, ?, ?)
            """,
            [INDICATOR_CODE, *PILOT_STATIONS],
        ).fetchone()[0]
        checks.append(
            _check(
                "pilot_mapping",
                "OK" if mapping_count == 3 else "FAIL",
                f"trd001 point mappings={mapping_count}",
                "确认 std_point_catalog 中 3 个试点场站都已入库",
            )
        )

        raw_count = conn.execute(
            "SELECT COUNT(*) FROM ts_raw_value WHERE indicator_code = ?",
            [INDICATOR_CODE],
        ).fetchone()[0]
        raw_status = "OK" if raw_count > 0 else "WARN"
        checks.append(
            _check(
                "raw_rows",
                raw_status,
                f"ts_raw_value rows={raw_count}",
                "可先执行 python pipeline/20_indicator_batch.py --task demo 自动装载样例，或先跑 python pipeline/01_load_historical.py",
            )
        )
    finally:
        conn.close()
    return checks


def execute_task(
    conn: duckdb.DuckDBPyConnection,
    *,
    task_name: str,
    steps: list[str],
    db_path: Path,
    output_dir: Path,
    source_file: Path | str = DEFAULT_SOURCE_FILE,
    range_from: datetime | None = None,
    range_to: datetime | None = None,
    verify_batch_id: str | None = None,
) -> dict[str, Any]:
    indicator_code = task_indicator_code(task_name)
    indicator_slug = task_indicator_slug(task_name)
    is_derived_task = indicator_code == DERIVED_INDICATOR_CODE

    if task_name == "backfill" and (range_from is None or range_to is None):
        raise IndicatorBatchError(
            "IND-BACKFILL-RANGE",
            "backfill 任务必须同时提供 --from 和 --to。",
            "例如：python pipeline/20_indicator_batch.py --task backfill --from 2024-12-09T11:40:00 --to 2024-12-11T17:00:00",
        )

    step_code = task_name.upper()
    run_id, batch_id = next_batch_identity(conn, step_code)
    start_batch(
        conn,
        batch_id=batch_id,
        run_id=run_id,
        task_name=task_name,
        note=f"steps={','.join(steps)}",
        station_codes=",".join(PILOT_STATIONS),
        indicator_codes=indicator_code,
    )

    step_results: dict[str, Any] = {}
    status = "SUCCESS"
    total_points = 0
    ok_count = 0
    err_count = 0
    acceptance: list[dict[str, Any]] = []
    accepted_batch_id: str | None = None
    report_path: Path | None = None
    acceptance_report_path: Path | None = None

    try:
        for step in steps:
            if step == "register":
                registration = (
                    register_derived_metadata(conn, batch_id=batch_id)
                    if is_derived_task
                    else register_metadata(conn, batch_id=batch_id)
                )
                step_results[step] = {
                    "status": "OK",
                    "detail": f"bindings={registration['binding_count']} formula_versions={registration['formula_versions']}",
                }
            elif step == "load_sample_raw":
                loaded = load_sample_raw(conn, db_path=db_path, source_file=Path(source_file))
                step_results[step] = {
                    "status": "OK",
                    "detail": f"rows_written={loaded['rows_written']} raw_batch={loaded['batch_id']}",
                }
            elif step == "compute":
                computed = (
                    compute_derived_results(conn, batch_id=batch_id)
                    if is_derived_task
                    else compute_results(conn, batch_id=batch_id, range_from=range_from, range_to=range_to)
                )
                total_points = computed["rows_written"]
                ok_count = computed["rows_written"]
                step_results[step] = {
                    "status": "OK",
                    "detail": f"rows_written={computed['rows_written']} warnings={computed['quality_warn_rows']}",
                    **computed,
                }
            elif step == "verify":
                verify_target = verify_batch_id
                if verify_target is None and "compute" in steps:
                    verify_target = batch_id
                accepted_batch_id, acceptance = (
                    verify_derived_results(conn, batch_id=verify_target, current_batch_id=batch_id)
                    if is_derived_task
                    else verify_results(conn, batch_id=verify_target, current_batch_id=batch_id)
                )
                failed_checks = [item for item in acceptance if item["status"] == "FAIL"]
                if failed_checks:
                    first_failure = failed_checks[0]
                    step_results[step] = {
                        "status": "FAIL",
                        "detail": f"{first_failure['name']} -> {first_failure['detail']}",
                    }
                    raise IndicatorBatchError(
                        "IND-VERIFY-FAILED",
                        f"验收失败：{first_failure['name']} -> {first_failure['detail']}",
                        f"查看 data/output/indicator_acceptance_report__{indicator_slug}.md，修复失败项后重新执行任务。",
                    )
                step_results[step] = {
                    "status": "OK",
                    "detail": f"checks={len(acceptance)} target_batch={accepted_batch_id}",
                }

        note = f"task={task_name}"
    except IndicatorBatchError as exc:
        status = "FAILED"
        err_count = max(err_count, 1)
        note = str(exc)
        step_results["failed"] = {"status": "FAIL", "detail": note}
        raise
    finally:
        if total_points == 0 and "compute" not in steps:
            total_points = len(steps)
            ok_count = len([s for s in step_results.values() if s.get("status") == "OK"])
            err_count = max(0, len(steps) - ok_count)
        finish_batch(
            conn,
            batch_id=batch_id,
            status=status,
            total_points=total_points,
            ok_count=ok_count,
            err_count=err_count,
            note=note if 'note' in locals() else f"task={task_name}",
        )
        report_path = output_dir / f"indicator_batch_report__{task_name}__{batch_id}.md"
        legacy_report_path = output_dir / f"indicator_batch_report__{task_name}.md"
        render_batch_report(
            out_path=report_path,
            task_name=task_name,
            batch_id=batch_id,
            steps=steps,
            range_from=range_from.isoformat(sep=" ") if range_from else None,
            range_to=range_to.isoformat(sep=" ") if range_to else None,
            step_results=step_results,
        )
        render_batch_report(
            out_path=legacy_report_path,
            task_name=task_name,
            batch_id=batch_id,
            steps=steps,
            range_from=range_from.isoformat(sep=" ") if range_from else None,
            range_to=range_to.isoformat(sep=" ") if range_to else None,
            step_results=step_results,
        )
        if acceptance:
            acceptance_report_path = output_dir / f"indicator_acceptance_report__{indicator_slug}__{accepted_batch_id or batch_id}.md"
            legacy_acceptance_path = output_dir / f"indicator_acceptance_report__{indicator_slug}.md"
            render_acceptance_report(
                out_path=acceptance_report_path,
                batch_id=accepted_batch_id or batch_id,
                acceptance=acceptance,
            )
            render_acceptance_report(
                out_path=legacy_acceptance_path,
                batch_id=accepted_batch_id or batch_id,
                acceptance=acceptance,
            )
        result_batch_id = accepted_batch_id or (batch_id if "compute" in steps else None)
        result_summary = summarize_result_batch(
            conn,
            indicator_code=indicator_code,
            result_batch_id=result_batch_id,
        )
        upsert_batch_result(
            conn,
            batch_id=batch_id,
            indicator_code=indicator_code,
            task_name=task_name,
            status=status,
            result_batch_id=result_summary["result_batch_id"],
            result_row_count=result_summary["result_row_count"],
            result_station_count=result_summary["result_station_count"],
            lineage_row_count=result_summary["lineage_row_count"],
            result_min_ts=result_summary["result_min_ts"],
            result_max_ts=result_summary["result_max_ts"],
            result_unit=result_summary["result_unit"],
            result_status_summary=result_summary["result_status_summary"],
            step_results=step_results,
            acceptance=acceptance,
            report_path=str(report_path) if report_path else None,
            acceptance_report_path=str(acceptance_report_path) if acceptance_report_path else None,
        )

    return {
        "batch_id": batch_id,
        "status": status,
        "step_results": step_results,
        "acceptance": acceptance,
        "report_path": str(report_path) if report_path else None,
        "acceptance_report_path": str(acceptance_report_path) if acceptance_report_path else None,
    }


def register_metadata(conn: duckdb.DuckDBPyConnection, *, batch_id: str) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT point_id, station_code, hist_table, hist_field, rt_point_id, point_role, unit
          FROM std_point_catalog
         WHERE indicator_code = ?
           AND station_code IN (?, ?, ?)
         ORDER BY station_code
        """,
        [INDICATOR_CODE, *PILOT_STATIONS],
    ).fetchall()
    if len(rows) != 3:
        raise IndicatorBatchError(
            "IND-BINDING-MISSING",
            f"TRD-001 标准测点目录不完整，当前只找到 {len(rows)} 条试点映射。",
            "先执行 python pipeline/00_init_mdm.py --reset，确认 std_point_catalog 已加载 3 条 TRD-001 映射。",
        )

    by_station = {row[1]: row for row in rows}
    missing_stations = sorted(set(PILOT_STATIONS) - set(by_station))
    if missing_stations:
        raise IndicatorBatchError(
            "IND-BINDING-STATION",
            f"缺少试点场站绑定：{missing_stations}",
            "确认 std_point_catalog 中 TRD-001 的 3 个试点场站都存在。",
        )

    indicator_row = {
        "indicator_code": INDICATOR_CODE,
        "indicator_name": "交易有功功率",
        "business_domain": "TRADING",
        "indicator_category": "POWER",
        "unit": "kW",
        "unit_canonical": "kW",
        "sample_freq": "5min",
        "aggregation_method": "直采",
        "calc_mode": "DIRECT",
        "formula_desc": "IDENTITY(PRIMARY)",
        "time_granularity": "5min",
        "missing_policy": "BLOCK_IF_PRIMARY_MISSING",
        "source_system": "JIKONG",
        "owner": None,
        "status": "ACTIVE",
        "version_no": VERSION_NO,
        "effective_from": datetime(2024, 12, 9, 11, 40, 0),
        "effective_to": None,
        "quality_gate_policy": "BLOCK_ON_ERROR_PASS_WARN",
    }
    formula_row = {
        "formula_version_id": "FORM-TRD001-v1",
        "indicator_code": INDICATOR_CODE,
        "version_no": VERSION_NO,
        "calc_mode": "DIRECT",
        "formula_expr": "IDENTITY(PRIMARY)",
        "missing_policy": "BLOCK_IF_PRIMARY_MISSING",
        "quality_gate_policy": "BLOCK_ON_ERROR_PASS_WARN",
        "lineage_mode": "ONE_TO_ONE",
    }

    binding_rows: list[dict[str, Any]] = []
    for station_code in PILOT_STATIONS:
        point_id, _, hist_table, hist_field, rt_point_id, point_role, source_unit = by_station[station_code]
        seed = EXPECTED_BINDINGS[station_code]
        if point_id != seed["point_id"]:
            raise IndicatorBatchError(
                "IND-BINDING-POINT",
                f"{station_code} 绑定 point_id 异常：期望 {seed['point_id']}，实际 {point_id}",
                "重新初始化 schema，或检查 std_point_catalog 中 TRD-001 的 point_id 是否被误改。",
            )
        binding_rows.append(
            {
                "binding_id": seed["binding_id"],
                "indicator_code": INDICATOR_CODE,
                "version_no": VERSION_NO,
                "scope_type": "station",
                "scope_key": station_code,
                "point_id": point_id,
                "point_role": point_role or "PRIMARY",
                "hist_table": hist_table,
                "hist_field": hist_field,
                "rt_point_id": rt_point_id,
                "source_unit": source_unit or "kW",
                "canonical_unit": "kW",
                "convert_expr": "IDENTITY",
                "binding_priority": 1,
                "mapping_status": "CONFIRMED",
                "evidence_ref": seed["evidence_ref"],
            }
        )

    upsert_indicator_registration(
        conn,
        batch_id=batch_id,
        indicator_row=indicator_row,
        formula_row=formula_row,
        binding_rows=binding_rows,
    )
    return {"binding_count": len(binding_rows), "formula_versions": 1}


def register_derived_metadata(conn: duckdb.DuckDBPyConnection, *, batch_id: str) -> dict[str, Any]:
    base_rows = conn.execute(
        """
        SELECT point_id, station_code
          FROM std_point_catalog
         WHERE indicator_code = ?
           AND station_code IN (?, ?, ?)
         ORDER BY station_code
        """,
        [INDICATOR_CODE, *PILOT_STATIONS],
    ).fetchall()
    if len(base_rows) != 3:
        raise IndicatorBatchError(
            "IND-H1-BINDING-MISSING",
            f"TRD-001 上游测点目录不完整，当前只找到 {len(base_rows)} 条试点映射。",
            "先执行 python pipeline/00_init_mdm.py --reset，并确保 TRD-001 的 3 个测点已入库。",
        )

    by_station = {row[1]: row[0] for row in base_rows}
    indicator_row = {
        "indicator_code": DERIVED_INDICATOR_CODE,
        "indicator_name": "交易有功功率（1小时汇总）",
        "business_domain": "TRADING",
        "indicator_category": "POWER",
        "unit": "MIXED",
        "unit_canonical": "MIXED",
        "sample_freq": "1h",
        "aggregation_method": "派生计算",
        "calc_mode": "DERIVED",
        "formula_desc": "STATION_HOURLY = AVG_1H(TRD-001 station results in kW); TOTAL = SUM(STATION_HOURLY) / 1000",
        "time_granularity": "1h",
        "missing_policy": "BLOCK_IF_UPSTREAM_MISSING",
        "source_system": "JIKONG",
        "owner": None,
        "status": "ACTIVE",
        "version_no": VERSION_NO,
        "effective_from": DERIVED_WINDOW_START,
        "effective_to": None,
        "quality_gate_policy": "BLOCK_ON_ERROR_PASS_WARN",
    }
    formula_row = {
        "formula_version_id": "FORM-TRD001H1-v1",
        "indicator_code": DERIVED_INDICATOR_CODE,
        "version_no": VERSION_NO,
        "calc_mode": "DERIVED",
        "formula_expr": "AVG_1H(TRD001 station result) -> SUM(station_hourly) / 1000",
        "missing_policy": "BLOCK_IF_UPSTREAM_MISSING",
        "quality_gate_policy": "BLOCK_ON_ERROR_PASS_WARN",
        "lineage_mode": "RESULT_TO_RESULT",
    }

    binding_rows: list[dict[str, Any]] = []
    for station_code in PILOT_STATIONS:
        point_id = by_station[station_code]
        seed = DERIVED_EXPECTED_BINDINGS[station_code]
        binding_rows.append(
            {
                "binding_id": seed["binding_id"],
                "indicator_code": DERIVED_INDICATOR_CODE,
                "version_no": VERSION_NO,
                "scope_type": "station",
                "scope_key": station_code,
                "binding_kind": "indicator_result",
                "source_indicator_code": INDICATOR_CODE,
                "source_scope_type": "station",
                "source_scope_key": station_code,
                "point_id": point_id,
                "point_role": "PRIMARY",
                "hist_table": None,
                "hist_field": None,
                "rt_point_id": None,
                "source_unit": "kW",
                "canonical_unit": "kW",
                "convert_expr": "AVG_1H",
                "binding_priority": 1,
                "mapping_status": "CONFIRMED",
                "evidence_ref": seed["source_binding_id"],
            }
        )

    binding_rows.append(
        {
            "binding_id": DERIVED_TOTAL_BINDING["binding_id"],
            "indicator_code": DERIVED_INDICATOR_CODE,
            "version_no": VERSION_NO,
            "scope_type": DERIVED_TOTAL_BINDING["scope_type"],
            "scope_key": DERIVED_TOTAL_BINDING["scope_key"],
            "binding_kind": "aggregate",
            "source_indicator_code": DERIVED_INDICATOR_CODE,
            "source_scope_type": "station",
            "source_scope_key": None,
            "point_id": None,
            "point_role": "ROLLUP",
            "hist_table": None,
            "hist_field": None,
            "rt_point_id": None,
            "source_unit": "kW",
            "canonical_unit": "MW",
            "convert_expr": "SUM_THEN_DIVIDE_BY_1000",
            "binding_priority": 99,
            "mapping_status": "CONFIRMED",
            "evidence_ref": "DERIVED_FROM_TRD001_HOURLY",
        }
    )

    upsert_indicator_registration(
        conn,
        batch_id=batch_id,
        indicator_row=indicator_row,
        formula_row=formula_row,
        binding_rows=binding_rows,
    )
    return {"binding_count": len(binding_rows), "formula_versions": 1}


def load_sample_raw(
    conn: duckdb.DuckDBPyConnection,
    *,
    db_path: Path,
    source_file: Path,
) -> dict[str, Any]:
    module = _load_numeric_module("01_load_historical.py", "indicator_hist_loader")
    return module.run(db_path, source_file)


def compute_results(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str,
    range_from: datetime | None,
    range_to: datetime | None,
) -> dict[str, Any]:
    raw_rows = conn.execute(
        """
        WITH current_bindings AS (
            SELECT
                binding_id, scope_type, scope_key, point_role, point_id,
                hist_table, hist_field, source_unit, canonical_unit, convert_expr
              FROM (
                SELECT
                    binding_id, scope_type, scope_key, point_role, point_id,
                    hist_table, hist_field, source_unit, canonical_unit, convert_expr, mapping_status,
                    ROW_NUMBER() OVER (
                        PARTITION BY scope_type, scope_key, point_role
                        ORDER BY created_at DESC, batch_id DESC, binding_id DESC
                    ) AS binding_rank
                  FROM cfg_indicator_binding
                 WHERE indicator_code = ?
                   AND version_no = ?
              ) ranked_bindings
             WHERE binding_rank = 1
               AND mapping_status = 'CONFIRMED'
        ),
        resolved_raw AS (
            SELECT
                binding_id, scope_type, scope_key, point_role,
                hist_table, hist_field, source_unit, canonical_unit, convert_expr,
                station_code, point_id, ts, value, unit, source_batch_id
              FROM (
                SELECT
                    b.binding_id, b.scope_type, b.scope_key, b.point_role,
                    b.hist_table, b.hist_field, b.source_unit, b.canonical_unit, b.convert_expr,
                    r.station_code, r.point_id, r.ts, r.value, r.unit,
                    r.batch_id AS source_batch_id,
                    ROW_NUMBER() OVER (
                        PARTITION BY r.point_id, r.ts
                        ORDER BY COALESCE(lb.finished_at, lb.started_at) DESC, r.created_at DESC, r.id DESC
                    ) AS raw_rank
                  FROM ts_raw_value r
                  JOIN current_bindings b
                    ON b.point_id = r.point_id
                  JOIN log_batch lb
                    ON lb.batch_id = r.batch_id
                   AND lb.status = 'SUCCESS'
                 WHERE r.indicator_code = ?
                   AND (? IS NULL OR r.ts >= ?)
                   AND (? IS NULL OR r.ts <= ?)
              ) ranked
             WHERE raw_rank = 1
        )
        SELECT
            binding_id, scope_type, scope_key, point_role,
            hist_table, hist_field, source_unit, canonical_unit, convert_expr,
            station_code, point_id, ts, value, unit, source_batch_id
          FROM resolved_raw
         ORDER BY station_code, point_id, ts
        """,
        [INDICATOR_CODE, VERSION_NO, INDICATOR_CODE, range_from, range_from, range_to, range_to],
    ).fetchall()
    if not raw_rows:
        raise IndicatorBatchError(
            "IND-RAW-MISSING",
            "没有找到可计算的 TRD-001 原始值。",
            "先执行 python pipeline/20_indicator_batch.py --task demo，或先跑 python pipeline/01_load_historical.py 导入样例。",
        )

    quality_map = _load_quality_map(conn, range_from=range_from, range_to=range_to)
    blocked = [
        {"point_id": row[8], "ts": row[9].isoformat(sep=' '), "detail": quality_map[(row[8], row[9])]["detail"]}
        for row in raw_rows
        if quality_map.get((row[8], row[9]), {}).get("has_error")
    ]
    if blocked:
        sample = blocked[0]
        raise IndicatorBatchError(
            "IND-QUALITY-BLOCK",
            f"存在 ERROR 级质检结果，已阻断计算。首条阻断记录：point_id={sample['point_id']} ts={sample['ts']} detail={sample['detail']}",
            "先修复 ts_quality_result 中的 ERROR 记录，或确认质检任务是否已正确执行。",
        )

    result_rows: list[dict[str, Any]] = []
    lineage_rows: list[dict[str, Any]] = []
    warn_rows = 0
    stations: set[str] = set()
    for (
        binding_id,
        scope_type,
        scope_key,
        point_role,
        hist_table,
        hist_field,
        source_unit,
        canonical_unit,
        convert_expr,
        station_code,
        point_id,
        ts_value,
        value,
        unit,
        source_batch_id,
    ) in raw_rows:
        quality = quality_map.get((point_id, ts_value))
        quality_summary = "UNCHECKED"
        if quality:
            quality_summary = "WARN" if quality["has_warn"] else "PASS"
            if quality["has_warn"]:
                warn_rows += 1

        result_id = _make_result_id(batch_id=batch_id, binding_id=binding_id, ts_value=ts_value)
        stations.add(station_code)
        dimension_snapshot = {
            "station_code": station_code,
            "scope_type": scope_type,
            "scope_key": scope_key,
            "point_id": point_id,
        }
        result_rows.append(
            {
                "result_id": result_id,
                "batch_id": batch_id,
                "binding_id": binding_id,
                "station_code": station_code,
                "indicator_code": INDICATOR_CODE,
                "version_no": VERSION_NO,
                "scope_type": scope_type,
                "scope_key": scope_key,
                "dimension_snapshot": dimension_snapshot,
                "ts": ts_value,
                "value": _normalize_result_value(
                    value=value,
                    raw_unit=unit,
                    source_unit=source_unit,
                    canonical_unit=canonical_unit,
                    convert_expr=convert_expr,
                ),
                "unit": canonical_unit or unit or "MW",
                "result_status": "SUCCESS",
                "quality_summary": quality_summary,
            }
        )
        lineage_rows.append(
            {
                "lineage_id": _make_lineage_id(result_id=result_id, source_point_id=point_id),
                "result_id": result_id,
                "batch_id": batch_id,
                "source_entity_type": "RAW_VALUE",
                "source_batch_id": source_batch_id,
                "source_result_id": None,
                "source_indicator_code": INDICATOR_CODE,
                "source_point_id": point_id,
                "source_hist_table": hist_table,
                "source_hist_field": hist_field,
                "source_ts": ts_value,
                "source_value": _resolve_source_value(
                    value=value,
                    raw_unit=unit,
                    source_unit=source_unit,
                    convert_expr=convert_expr,
                ),
                "source_unit": source_unit or unit,
                "normalized_value": _normalize_result_value(
                    value=value,
                    raw_unit=unit,
                    source_unit=source_unit,
                    canonical_unit=canonical_unit,
                    convert_expr=convert_expr,
                ),
                "role": point_role,
                "transform_expr": convert_expr or "IDENTITY",
                "applied_formula_fragment": "IDENTITY(PRIMARY)",
            }
        )

    insert_results(conn, result_rows=result_rows, lineage_rows=lineage_rows)
    return {
        "rows_written": len(result_rows),
        "lineage_written": len(lineage_rows),
        "quality_warn_rows": warn_rows,
        "stations": sorted(stations),
    }


def compute_derived_results(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str,
) -> dict[str, Any]:
    upstream_batch_id = _find_latest_successful_result_batch_for_indicator(conn, INDICATOR_CODE)
    if upstream_batch_id is None:
        raise IndicatorBatchError(
            "IND-H1-UPSTREAM-MISSING",
            "没有找到可用于派生的 TRD-001 成功结果批次。",
            "先执行 python pipeline/20_indicator_batch.py --task demo，生成 TRD-001 的 5 分钟结果。",
        )

    upstream_rows = conn.execute(
        """
        SELECT result_id, binding_id, station_code, scope_key, ts, value, unit, quality_summary
          FROM ts_indicator_result
         WHERE indicator_code = ?
           AND batch_id = ?
           AND ts >= ?
           AND ts < ?
         ORDER BY station_code, ts, result_id
        """,
        [INDICATOR_CODE, upstream_batch_id, DERIVED_WINDOW_START, DERIVED_WINDOW_END],
    ).fetchall()
    if not upstream_rows:
        raise IndicatorBatchError(
            "IND-H1-UPSTREAM-WINDOW-EMPTY",
            "指定 1 小时窗口内没有 TRD-001 上游结果。",
            "确认 demo 已运行成功，并检查 2024-12-09 12:00:00–13:00:00 是否存在 5 分钟结果。",
        )

    binding_rows = conn.execute(
        """
        SELECT binding_id, scope_key, point_id, source_unit, canonical_unit, convert_expr
          FROM (
            SELECT
                binding_id, scope_key, point_id, source_unit, canonical_unit, convert_expr, mapping_status,
                ROW_NUMBER() OVER (
                    PARTITION BY scope_key
                    ORDER BY created_at DESC, batch_id DESC, binding_id DESC
                ) AS binding_rank
              FROM cfg_indicator_binding
             WHERE indicator_code = ?
               AND version_no = ?
               AND mapping_status = 'CONFIRMED'
          ) ranked
         WHERE binding_rank = 1
        """,
        [DERIVED_INDICATOR_CODE, VERSION_NO],
    ).fetchall()
    binding_by_scope = {row[1]: row for row in binding_rows}
    missing_scopes = [scope for scope in (*PILOT_STATIONS, DERIVED_TOTAL_SCOPE_KEY) if scope not in binding_by_scope]
    if missing_scopes:
        raise IndicatorBatchError(
            "IND-H1-BINDING-NOTREADY",
            f"小时级派生指标绑定未准备完成：{missing_scopes}",
            "先执行 demo_h1 的 register 步骤，或重新运行 demo_h1。",
        )

    upstream_by_station: dict[str, list[tuple[Any, ...]]] = {station: [] for station in PILOT_STATIONS}
    for row in upstream_rows:
        upstream_by_station.setdefault(row[2], []).append(row)

    for station_code in PILOT_STATIONS:
        rows = upstream_by_station.get(station_code, [])
        if len(rows) != 12:
            raise IndicatorBatchError(
                "IND-H1-UPSTREAM-INCOMPLETE",
                f"{station_code} 在 1 小时窗口内需要 12 条 5 分钟结果，实际 {len(rows)} 条。",
                "先检查 TRD-001 上游批次是否完整写出该小时窗口的 12 条结果。",
            )

    result_rows: list[dict[str, Any]] = []
    lineage_rows: list[dict[str, Any]] = []
    station_values_kw: dict[str, float] = {}
    warn_rows = 0

    for station_code in PILOT_STATIONS:
        station_rows = upstream_by_station[station_code]
        station_binding_id, _, point_id, _, canonical_unit, convert_expr = binding_by_scope[station_code]
        station_avg_kw = sum(float(row[5]) for row in station_rows if row[5] is not None) / len(station_rows)
        station_values_kw[station_code] = station_avg_kw
        has_warn = any(row[7] == "WARN" for row in station_rows)
        if has_warn:
            warn_rows += 1
        result_id = _make_result_id(batch_id=batch_id, binding_id=station_binding_id, ts_value=DERIVED_WINDOW_START)
        result_rows.append(
            {
                "result_id": result_id,
                "batch_id": batch_id,
                "binding_id": station_binding_id,
                "station_code": station_code,
                "indicator_code": DERIVED_INDICATOR_CODE,
                "version_no": VERSION_NO,
                "scope_type": "station",
                "scope_key": station_code,
                "dimension_snapshot": {
                    "station_code": station_code,
                    "scope_type": "station",
                    "scope_key": station_code,
                    "point_id": point_id,
                    "window_start": DERIVED_WINDOW_START.isoformat(sep=" "),
                    "window_end": DERIVED_WINDOW_END.isoformat(sep=" "),
                    "is_derived": True,
                },
                "ts": DERIVED_WINDOW_START,
                "value": station_avg_kw,
                "unit": canonical_unit or "kW",
                "result_status": "SUCCESS",
                "quality_summary": "WARN" if has_warn else "PASS",
            }
        )
        for upstream_result_id, _, _, _, source_ts, source_value, source_unit, _ in station_rows:
            lineage_rows.append(
                {
                    "lineage_id": _make_result_lineage_id(result_id=result_id, source_result_id=upstream_result_id),
                    "result_id": result_id,
                    "batch_id": batch_id,
                    "source_entity_type": "INDICATOR_RESULT",
                    "source_batch_id": upstream_batch_id,
                    "source_result_id": upstream_result_id,
                    "source_indicator_code": INDICATOR_CODE,
                    "source_point_id": point_id,
                    "source_hist_table": None,
                    "source_hist_field": None,
                    "source_ts": source_ts,
                    "source_value": source_value,
                    "source_unit": source_unit,
                    "normalized_value": source_value,
                    "role": "PRIMARY",
                    "transform_expr": convert_expr or "AVG_1H",
                    "applied_formula_fragment": "AVG_1H(TRD001_RESULT)",
                }
            )

    total_binding_id, _, _, _, total_canonical_unit, total_convert_expr = binding_by_scope[DERIVED_TOTAL_SCOPE_KEY]
    total_value_kw = sum(station_values_kw.values())
    total_value_mw = total_value_kw / 1000.0
    total_result_id = _make_result_id(batch_id=batch_id, binding_id=total_binding_id, ts_value=DERIVED_WINDOW_START)
    result_rows.append(
        {
            "result_id": total_result_id,
            "batch_id": batch_id,
            "binding_id": total_binding_id,
            "station_code": DERIVED_TOTAL_SCOPE_KEY,
            "indicator_code": DERIVED_INDICATOR_CODE,
            "version_no": VERSION_NO,
            "scope_type": "portfolio_total",
            "scope_key": DERIVED_TOTAL_SCOPE_KEY,
            "dimension_snapshot": {
                "station_code": DERIVED_TOTAL_SCOPE_KEY,
                "scope_type": "portfolio_total",
                "scope_key": DERIVED_TOTAL_SCOPE_KEY,
                "window_start": DERIVED_WINDOW_START.isoformat(sep=" "),
                "window_end": DERIVED_WINDOW_END.isoformat(sep=" "),
                "is_derived": True,
            },
            "ts": DERIVED_WINDOW_START,
            "value": total_value_mw,
            "unit": total_canonical_unit or "MW",
            "result_status": "SUCCESS",
            "quality_summary": "PASS",
        }
    )
    for station_code in PILOT_STATIONS:
        station_binding_id = binding_by_scope[station_code][0]
        station_result_id = _make_result_id(batch_id=batch_id, binding_id=station_binding_id, ts_value=DERIVED_WINDOW_START)
        lineage_rows.append(
            {
                "lineage_id": _make_result_lineage_id(result_id=total_result_id, source_result_id=station_result_id),
                "result_id": total_result_id,
                "batch_id": batch_id,
                "source_entity_type": "INDICATOR_RESULT",
                "source_batch_id": batch_id,
                "source_result_id": station_result_id,
                "source_indicator_code": DERIVED_INDICATOR_CODE,
                "source_point_id": DERIVED_EXPECTED_BINDINGS[station_code]["point_id"],
                "source_hist_table": None,
                "source_hist_field": None,
                "source_ts": DERIVED_WINDOW_START,
                "source_value": station_values_kw[station_code],
                "source_unit": "kW",
                "normalized_value": station_values_kw[station_code] / 1000.0,
                "role": "ROLLUP",
                "transform_expr": total_convert_expr or "SUM_THEN_DIVIDE_BY_1000",
                "applied_formula_fragment": "SUM(STATION_HOURLY_KW)/1000",
            }
        )

    insert_results(conn, result_rows=result_rows, lineage_rows=lineage_rows)
    return {
        "rows_written": len(result_rows),
        "lineage_written": len(lineage_rows),
        "quality_warn_rows": warn_rows,
        "stations": sorted(PILOT_STATIONS),
        "window_start": DERIVED_WINDOW_START.isoformat(sep=" "),
        "window_end": DERIVED_WINDOW_END.isoformat(sep=" "),
        "upstream_batch_id": upstream_batch_id,
    }


def verify_results(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str | None,
    current_batch_id: str | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    batch_id = _resolve_verification_batch(
        conn,
        requested_batch_id=batch_id,
        current_batch_id=current_batch_id,
    )

    result_summary = conn.execute(
        """
        SELECT COUNT(*), COUNT(DISTINCT station_code), COUNT(DISTINCT unit),
               COUNT(DISTINCT binding_id), CAST(MIN(ts) AS VARCHAR), CAST(MAX(ts) AS VARCHAR)
          FROM ts_indicator_result
         WHERE batch_id = ? AND indicator_code = ?
        """,
        [batch_id, INDICATOR_CODE],
    ).fetchone()
    source_count = conn.execute(
        """
        SELECT COUNT(*)
          FROM ts_indicator_lineage l
          JOIN ts_raw_value raw
            ON raw.batch_id = l.source_batch_id
           AND raw.point_id = l.source_point_id
           AND raw.ts = l.source_ts
         WHERE l.batch_id = ?
           AND l.source_entity_type = 'RAW_VALUE'
        """,
        [batch_id],
    ).fetchone()[0]
    lineage_count = conn.execute(
        "SELECT COUNT(*) FROM ts_indicator_lineage WHERE batch_id = ?",
        [batch_id],
    ).fetchone()[0]
    missing_lineage = conn.execute(
        """
        SELECT COUNT(*)
          FROM ts_indicator_result r
         WHERE r.batch_id = ?
           AND NOT EXISTS (
             SELECT 1 FROM ts_indicator_lineage l
              WHERE l.result_id = r.result_id
           )
        """,
        [batch_id],
    ).fetchone()[0]
    mismatches = _count_result_mismatches(conn, batch_id=batch_id)

    previous = _find_previous_comparable_batch(conn, batch_id=batch_id)
    acceptance = [
        _accept("binding_coverage", "PASS" if result_summary[3] == 3 else "FAIL", f"distinct_bindings={result_summary[3]}"),
        _accept("row_count_matches_source", "PASS" if result_summary[0] == source_count else "FAIL", f"results={result_summary[0]} source={source_count} range={result_summary[4]}->{result_summary[5]}"),
        _accept("lineage_complete", "PASS" if lineage_count == result_summary[0] and missing_lineage == 0 else "FAIL", f"lineage={lineage_count} missing={missing_lineage}"),
        _accept("unit_is_kw", "PASS" if result_summary[2] == 1 and _all_units_kw(conn, batch_id) else "FAIL", "all result units should be kW"),
        _accept("value_matches_raw", "PASS" if mismatches == 0 else "FAIL", f"mismatches={mismatches}"),
    ]

    if previous is None:
        acceptance.append(_accept("rerun_consistency", "SKIP", "no previous comparable successful batch"))
    else:
        diff_count = conn.execute(
            """
            SELECT COUNT(*)
              FROM (
                SELECT binding_id, ts, value, unit
                  FROM ts_indicator_result
                 WHERE batch_id = ?
                EXCEPT
                SELECT binding_id, ts, value, unit
                  FROM ts_indicator_result
                 WHERE batch_id = ?
              ) diff
            """,
            [batch_id, previous],
        ).fetchone()[0]
        acceptance.append(
            _accept(
                "rerun_consistency",
                "PASS" if diff_count == 0 else "FAIL",
                f"previous_batch={previous} diff_rows={diff_count}",
            )
        )

    return batch_id, acceptance


def verify_derived_results(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str | None,
    current_batch_id: str | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    batch_id = _resolve_verification_batch_for_indicator(
        conn,
        indicator_code=DERIVED_INDICATOR_CODE,
        requested_batch_id=batch_id,
        current_batch_id=current_batch_id,
        no_result_code="IND-H1-VERIFY-NORESULT",
        no_result_message="没有可验收的 TRD-001-H1 成功结果批次。",
        no_result_fix="先执行 python pipeline/20_indicator_batch.py --task demo_h1。",
    )

    result_rows = conn.execute(
        """
        SELECT binding_id, station_code, scope_type, scope_key, ts, value, unit
          FROM ts_indicator_result
         WHERE batch_id = ?
           AND indicator_code = ?
         ORDER BY scope_type, scope_key
        """,
        [batch_id, DERIVED_INDICATOR_CODE],
    ).fetchall()
    station_rows = [row for row in result_rows if row[2] == "station"]
    total_rows = [row for row in result_rows if row[2] == "portfolio_total"]
    lineage_count = conn.execute(
        "SELECT COUNT(*) FROM ts_indicator_lineage WHERE batch_id = ?",
        [batch_id],
    ).fetchone()[0]
    missing_lineage = conn.execute(
        """
        SELECT COUNT(*)
          FROM ts_indicator_result r
         WHERE r.batch_id = ?
           AND r.indicator_code = ?
           AND NOT EXISTS (
             SELECT 1 FROM ts_indicator_lineage l
              WHERE l.result_id = r.result_id
           )
        """,
        [batch_id, DERIVED_INDICATOR_CODE],
    ).fetchone()[0]
    lineages_by_result = dict(
        conn.execute(
            """
            SELECT result_id, COUNT(*)
              FROM ts_indicator_lineage
             WHERE batch_id = ?
             GROUP BY result_id
            """,
            [batch_id],
        ).fetchall()
    )

    station_value_by_code = {row[1]: float(row[5]) for row in station_rows}
    expected_station_values = _expected_station_hourly_values(conn, batch_id=batch_id)
    station_mismatch_count = 0
    for station_code, expected_value in expected_station_values.items():
        actual_value = station_value_by_code.get(station_code)
        if actual_value is None or abs(actual_value - expected_value) > 1e-9:
            station_mismatch_count += 1

    total_value = float(total_rows[0][5]) if total_rows else None
    expected_total_value = sum(expected_station_values.values()) / 1000.0
    total_matches = total_value is not None and abs(total_value - expected_total_value) <= 1e-9
    distinct_units = {row[6] for row in result_rows}
    station_unit_ok = {row[6] for row in station_rows} == {"kW"}
    total_unit_ok = {row[6] for row in total_rows} == {"MW"}
    station_lineage_ok = all(lineages_by_result.get(_make_result_id(batch_id=batch_id, binding_id=row[0], ts_value=DERIVED_WINDOW_START), 0) == 12 for row in station_rows)
    total_lineage_ok = all(lineages_by_result.get(_make_result_id(batch_id=batch_id, binding_id=row[0], ts_value=DERIVED_WINDOW_START), 0) == 3 for row in total_rows)
    previous = _find_previous_comparable_batch_for_indicator(conn, indicator_code=DERIVED_INDICATOR_CODE, batch_id=batch_id)

    acceptance = [
        _accept("row_count_is_4", "PASS" if len(result_rows) == 4 else "FAIL", f"results={len(result_rows)}"),
        _accept("station_results_is_3", "PASS" if len(station_rows) == 3 else "FAIL", f"station_results={len(station_rows)}"),
        _accept("total_result_is_1", "PASS" if len(total_rows) == 1 else "FAIL", f"total_results={len(total_rows)}"),
        _accept("time_bucket_is_window_start", "PASS" if all(row[4] == DERIVED_WINDOW_START for row in result_rows) else "FAIL", f"expected_ts={DERIVED_WINDOW_START.isoformat(sep=' ')}"),
        _accept("station_units_are_kw", "PASS" if station_unit_ok else "FAIL", f"units={sorted(distinct_units)}"),
        _accept("total_unit_is_mw", "PASS" if total_unit_ok else "FAIL", f"units={sorted(distinct_units)}"),
        _accept("station_values_match_hourly_avg", "PASS" if station_mismatch_count == 0 else "FAIL", f"mismatches={station_mismatch_count}"),
        _accept("total_value_matches_station_sum", "PASS" if total_matches else "FAIL", f"expected={expected_total_value} actual={total_value}"),
        _accept("lineage_complete", "PASS" if lineage_count == 39 and missing_lineage == 0 else "FAIL", f"lineage={lineage_count} missing={missing_lineage}"),
        _accept("station_lineage_count", "PASS" if station_lineage_ok else "FAIL", "each station result should have 12 upstream 5min rows"),
        _accept("total_lineage_count", "PASS" if total_lineage_ok else "FAIL", "total result should have 3 upstream station-hour rows"),
    ]

    if previous is None:
        acceptance.append(_accept("rerun_consistency", "SKIP", "no previous comparable successful batch"))
    else:
        diff_count = conn.execute(
            """
            SELECT COUNT(*)
              FROM (
                SELECT binding_id, ts, value, unit
                  FROM ts_indicator_result
                 WHERE batch_id = ?
                   AND indicator_code = ?
                EXCEPT
                SELECT binding_id, ts, value, unit
                  FROM ts_indicator_result
                 WHERE batch_id = ?
                   AND indicator_code = ?
              ) diff
            """,
            [batch_id, DERIVED_INDICATOR_CODE, previous, DERIVED_INDICATOR_CODE],
        ).fetchone()[0]
        acceptance.append(
            _accept(
                "rerun_consistency",
                "PASS" if diff_count == 0 else "FAIL",
                f"previous_batch={previous} diff_rows={diff_count}",
            )
        )

    return batch_id, acceptance


def _load_quality_map(
    conn: duckdb.DuckDBPyConnection,
    *,
    range_from: datetime | None,
    range_to: datetime | None,
) -> dict[tuple[str, datetime], dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT point_id, ts, check_rule, check_result
          FROM ts_quality_result
         WHERE indicator_code = ?
           AND point_id IS NOT NULL
           AND ts IS NOT NULL
           AND (? IS NULL OR ts >= ?)
           AND (? IS NULL OR ts <= ?)
        """,
        [INDICATOR_CODE, range_from, range_from, range_to, range_to],
    ).fetchall()
    quality_map: dict[tuple[str, datetime], dict[str, Any]] = {}
    for point_id, ts_value, check_rule, check_result in rows:
        key = (point_id, ts_value)
        item = quality_map.setdefault(key, {"has_error": False, "has_warn": False, "checks": []})
        item["checks"].append(f"{check_rule}:{check_result}")
        if check_result in {"ERROR", "FAIL"}:
            item["has_error"] = True
        elif check_result == "WARN":
            item["has_warn"] = True
        item["detail"] = "; ".join(item["checks"])
    return quality_map


def _all_units_kw(conn: duckdb.DuckDBPyConnection, batch_id: str) -> bool:
    rows = conn.execute(
        "SELECT DISTINCT unit FROM ts_indicator_result WHERE batch_id = ?",
        [batch_id],
    ).fetchall()
    return {row[0] for row in rows} == {"kW"}


def _find_previous_comparable_batch(conn: duckdb.DuckDBPyConnection, *, batch_id: str) -> str | None:
    return _find_previous_comparable_batch_for_indicator(conn, indicator_code=INDICATOR_CODE, batch_id=batch_id)


def _find_previous_comparable_batch_for_indicator(
    conn: duckdb.DuckDBPyConnection,
    *,
    indicator_code: str,
    batch_id: str,
) -> str | None:
    current = conn.execute(
        """
        SELECT COUNT(*), MIN(ts), MAX(ts)
          FROM ts_indicator_result
         WHERE batch_id = ?
           AND indicator_code = ?
        """,
        [batch_id, indicator_code],
    ).fetchone()
    previous = conn.execute(
        """
        SELECT r.batch_id
          FROM ts_indicator_result r
          JOIN log_batch lb
            ON lb.batch_id = r.batch_id
           AND lb.status = 'SUCCESS'
         WHERE indicator_code = ?
           AND r.batch_id <> ?
         GROUP BY r.batch_id
        HAVING COUNT(*) = ? AND MIN(ts) = ? AND MAX(ts) = ?
         ORDER BY MAX(COALESCE(lb.finished_at, lb.started_at)) DESC, r.batch_id DESC
         LIMIT 1
        """,
        [indicator_code, batch_id, current[0], current[1], current[2]],
    ).fetchone()
    return previous[0] if previous else None


def _resolve_verification_batch(
    conn: duckdb.DuckDBPyConnection,
    *,
    requested_batch_id: str | None,
    current_batch_id: str | None,
) -> str:
    return _resolve_verification_batch_for_indicator(
        conn,
        indicator_code=INDICATOR_CODE,
        requested_batch_id=requested_batch_id,
        current_batch_id=current_batch_id,
        no_result_code="IND-VERIFY-NORESULT",
        no_result_message="没有可验收的 TRD-001 成功结果批次。",
        no_result_fix="先执行 python pipeline/20_indicator_batch.py --task demo 或 --task run。",
    )


def _resolve_verification_batch_for_indicator(
    conn: duckdb.DuckDBPyConnection,
    *,
    indicator_code: str,
    requested_batch_id: str | None,
    current_batch_id: str | None,
    no_result_code: str,
    no_result_message: str,
    no_result_fix: str,
) -> str:
    if requested_batch_id is None:
        if current_batch_id and _batch_has_results_for_indicator(conn, indicator_code=indicator_code, batch_id=current_batch_id):
            return current_batch_id
        latest = _find_latest_successful_result_batch_for_indicator(conn, indicator_code)
        if latest is None:
            raise IndicatorBatchError(
                no_result_code,
                no_result_message,
                no_result_fix,
            )
        return latest

    if not _batch_has_results_for_indicator(conn, indicator_code=indicator_code, batch_id=requested_batch_id):
        raise IndicatorBatchError(
            "IND-VERIFY-BATCH-NOTFOUND",
            f"指定批次不存在或没有 {indicator_code} 结果：{requested_batch_id}",
            "先执行 --task verify 查看最新成功批，或确认 --batch-id 是否拼写正确。",
        )

    if requested_batch_id != current_batch_id:
        batch_status = _get_batch_status(conn, requested_batch_id)
        if batch_status != "SUCCESS":
            raise IndicatorBatchError(
                "IND-VERIFY-BATCH-STATUS",
                f"指定批次不是成功批次：{requested_batch_id} status={batch_status or 'UNKNOWN'}",
                "请改用成功批次，或直接省略 --batch-id 让系统自动选择最新成功批。",
            )
    return requested_batch_id


def _find_latest_successful_result_batch(conn: duckdb.DuckDBPyConnection) -> str | None:
    return _find_latest_successful_result_batch_for_indicator(conn, INDICATOR_CODE)


def _find_latest_successful_result_batch_for_indicator(
    conn: duckdb.DuckDBPyConnection,
    indicator_code: str,
) -> str | None:
    row = conn.execute(
        """
        SELECT r.batch_id
          FROM ts_indicator_result r
          JOIN log_batch lb
            ON lb.batch_id = r.batch_id
           AND lb.status = 'SUCCESS'
         WHERE r.indicator_code = ?
         GROUP BY r.batch_id
         ORDER BY MAX(COALESCE(lb.finished_at, lb.started_at)) DESC, r.batch_id DESC
         LIMIT 1
        """,
        [indicator_code],
    ).fetchone()
    return row[0] if row else None


def _batch_has_results(conn: duckdb.DuckDBPyConnection, batch_id: str) -> bool:
    return _batch_has_results_for_indicator(conn, indicator_code=INDICATOR_CODE, batch_id=batch_id)


def _batch_has_results_for_indicator(
    conn: duckdb.DuckDBPyConnection,
    *,
    indicator_code: str,
    batch_id: str,
) -> bool:
    count = conn.execute(
        "SELECT COUNT(*) FROM ts_indicator_result WHERE batch_id = ? AND indicator_code = ?",
        [batch_id, indicator_code],
    ).fetchone()[0]
    return count > 0


def _get_batch_status(conn: duckdb.DuckDBPyConnection, batch_id: str) -> str | None:
    row = conn.execute(
        "SELECT status FROM log_batch WHERE batch_id = ?",
        [batch_id],
    ).fetchone()
    return row[0] if row else None


def _check(name: str, status: str, detail: str, fix: str) -> dict[str, str]:
    return {"name": name, "status": status, "detail": detail, "fix": fix}


def _accept(name: str, status: str, detail: str) -> dict[str, Any]:
    return {"name": name, "status": status, "detail": detail}


def _make_result_id(*, batch_id: str, binding_id: str, ts_value: datetime) -> str:
    return f"RES-{batch_id}-{binding_id}-{ts_value.strftime('%Y%m%d%H%M%S')}"


def _make_lineage_id(*, result_id: str, source_point_id: str) -> str:
    return f"LIN-{result_id}-{source_point_id}"


def _make_result_lineage_id(*, result_id: str, source_result_id: str) -> str:
    return f"LIN-{result_id}-{source_result_id}"


def _normalize_result_value(
    *,
    value: float | None,
    raw_unit: str | None,
    source_unit: str | None,
    canonical_unit: str | None,
    convert_expr: str | None,
) -> float | None:
    if value is None:
        return None
    resolved_source_unit = source_unit or raw_unit or canonical_unit
    resolved_canonical_unit = canonical_unit or raw_unit or source_unit
    if not resolved_source_unit or not resolved_canonical_unit or resolved_source_unit == resolved_canonical_unit:
        return value
    if resolved_source_unit == "kW" and resolved_canonical_unit == "MW" and convert_expr == "DIVIDE_BY_1000":
        if raw_unit == "MW":
            return value
        return value / 1000.0
    if resolved_source_unit == "MW" and resolved_canonical_unit == "kW" and convert_expr == "MULTIPLY_BY_1000":
        if raw_unit == "kW":
            return value
        return value * 1000.0
    return value


def _resolve_source_value(
    *,
    value: float | None,
    raw_unit: str | None,
    source_unit: str | None,
    convert_expr: str | None,
) -> float | None:
    if value is None:
        return None
    resolved_source_unit = source_unit or raw_unit
    if not resolved_source_unit or raw_unit == resolved_source_unit:
        return value
    if raw_unit == "MW" and resolved_source_unit == "kW" and convert_expr == "DIVIDE_BY_1000":
        return value * 1000.0
    if raw_unit == "kW" and resolved_source_unit == "MW" and convert_expr == "MULTIPLY_BY_1000":
        return value / 1000.0
    return value


def _expected_station_hourly_values(conn: duckdb.DuckDBPyConnection, *, batch_id: str) -> dict[str, float]:
    rows = conn.execute(
        """
        SELECT station_code, AVG(value) AS hourly_avg_kw
          FROM ts_indicator_result
         WHERE indicator_code = ?
           AND batch_id = (
             SELECT r.batch_id
               FROM ts_indicator_result r
               JOIN log_batch lb
                 ON lb.batch_id = r.batch_id
                AND lb.status = 'SUCCESS'
              WHERE r.indicator_code = ?
                AND r.ts >= ?
                AND r.ts < ?
              GROUP BY r.batch_id
              ORDER BY MAX(COALESCE(lb.finished_at, lb.started_at)) DESC, r.batch_id DESC
              LIMIT 1
           )
           AND ts >= ?
           AND ts < ?
         GROUP BY station_code
        """,
        [INDICATOR_CODE, INDICATOR_CODE, DERIVED_WINDOW_START, DERIVED_WINDOW_END, DERIVED_WINDOW_START, DERIVED_WINDOW_END],
    ).fetchall()
    return {station_code: float(hourly_avg_kw) for station_code, hourly_avg_kw in rows}


def _count_result_mismatches(conn: duckdb.DuckDBPyConnection, *, batch_id: str) -> int:
    rows = conn.execute(
        """
        SELECT
            r.value AS result_value,
            r.unit AS result_unit,
            raw.value AS raw_value,
            raw.unit AS raw_unit,
            l.source_unit,
            b.canonical_unit,
            b.convert_expr
        FROM ts_indicator_result r
        JOIN ts_indicator_lineage l
          ON l.result_id = r.result_id
         AND l.source_entity_type = 'RAW_VALUE'
        JOIN ts_raw_value raw
          ON raw.batch_id = l.source_batch_id
         AND raw.point_id = l.source_point_id
         AND raw.ts = l.source_ts
        LEFT JOIN cfg_indicator_binding b
          ON b.binding_id = r.binding_id
        WHERE r.batch_id = ?
        """,
        [batch_id],
    ).fetchall()
    mismatch_count = 0
    for result_value, result_unit, raw_value, raw_unit, source_unit, canonical_unit, convert_expr in rows:
        expected_value = _normalize_result_value(
            value=raw_value,
            raw_unit=raw_unit,
            source_unit=source_unit,
            canonical_unit=canonical_unit,
            convert_expr=convert_expr,
        )
        expected_unit = canonical_unit or raw_unit or source_unit
        if result_value != expected_value or result_unit != expected_unit:
            mismatch_count += 1
    return mismatch_count


def _load_numeric_module(filename: str, module_name: str):
    path = PROJECT_ROOT / "pipeline" / filename
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise IndicatorBatchError(
            "IND-LOAD-MODULE",
            f"无法加载依赖模块: {filename}",
            "确认 pipeline 目录下的依赖脚本存在且未损坏。",
        )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
