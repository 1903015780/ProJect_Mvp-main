"""指标批处理持久化工具。"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

import duckdb

_BINDING_FIELD_NAMES = (
    "binding_kind",
    "source_indicator_code",
    "source_scope_type",
    "source_scope_key",
    "point_id",
    "hist_table",
    "hist_field",
    "rt_point_id",
    "source_unit",
    "canonical_unit",
    "convert_expr",
    "binding_priority",
    "mapping_status",
    "evidence_ref",
)


def _binding_signature(row: dict[str, Any]) -> tuple[Any, ...]:
    return tuple(row.get(field_name) for field_name in _BINDING_FIELD_NAMES)


def _binding_is_referenced(conn: duckdb.DuckDBPyConnection, binding_id: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM ts_indicator_result WHERE binding_id = ? LIMIT 1",
            [binding_id],
        ).fetchone()
        is not None
    )


def _binding_exists(conn: duckdb.DuckDBPyConnection, binding_id: str) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM cfg_indicator_binding WHERE binding_id = ? LIMIT 1",
            [binding_id],
        ).fetchone()
        is not None
    )


def _next_binding_id(conn: duckdb.DuckDBPyConnection, base_binding_id: str, batch_id: str) -> str:
    if not _binding_exists(conn, base_binding_id):
        return base_binding_id

    suffix = batch_id.replace(":", "-")
    candidate = f"{base_binding_id}--{suffix}"
    serial = 1
    while _binding_exists(conn, candidate):
        serial += 1
        candidate = f"{base_binding_id}--{suffix}-{serial}"
    return candidate


def _insert_binding_row(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str,
    binding_row: dict[str, Any],
    binding_id: str | None = None,
    mapping_status: str | None = None,
) -> str:
    resolved_binding_id = binding_id or _next_binding_id(conn, binding_row["binding_id"], batch_id)
    conn.execute(
        """
        INSERT INTO cfg_indicator_binding (
            binding_id, indicator_code, version_no, scope_type, scope_key,
            binding_kind, source_indicator_code, source_scope_type, source_scope_key,
            point_id, point_role, hist_table, hist_field, rt_point_id,
            source_unit, canonical_unit, convert_expr, binding_priority,
            mapping_status, evidence_ref, batch_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            resolved_binding_id,
            binding_row["indicator_code"],
            binding_row["version_no"],
            binding_row["scope_type"],
            binding_row["scope_key"],
            binding_row.get("binding_kind", "point"),
            binding_row.get("source_indicator_code"),
            binding_row.get("source_scope_type"),
            binding_row.get("source_scope_key"),
            binding_row["point_id"],
            binding_row["point_role"],
            binding_row["hist_table"],
            binding_row["hist_field"],
            binding_row["rt_point_id"],
            binding_row["source_unit"],
            binding_row["canonical_unit"],
            binding_row["convert_expr"],
            binding_row["binding_priority"],
            mapping_status or binding_row["mapping_status"],
            binding_row["evidence_ref"],
            batch_id,
        ],
    )
    return resolved_binding_id


def start_batch(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str,
    run_id: str,
    task_name: str,
    note: str,
    station_codes: str,
    indicator_codes: str,
) -> None:
    conn.execute(
        """
        INSERT INTO log_batch (
            batch_id, run_id, batch_type, source_file, data_source,
            station_codes, indicator_codes, started_at, status, note
        ) VALUES (?, ?, 'INDICATOR_TASK', ?, 'INDICATOR', ?, ?, ?, 'RUNNING', ?)
        """,
        [batch_id, run_id, f"task:{task_name}", station_codes, indicator_codes, datetime.utcnow(), note],
    )


def finish_batch(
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
           SET finished_at = ?,
               status = ?,
               total_points = ?,
               ok_count = ?,
               err_count = ?,
               note = ?
         WHERE batch_id = ?
        """,
        [datetime.utcnow(), status, total_points, ok_count, err_count, note, batch_id],
    )


def upsert_batch_result(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str,
    indicator_code: str,
    task_name: str,
    status: str,
    result_batch_id: str | None,
    result_row_count: int | None,
    result_station_count: int | None,
    lineage_row_count: int | None,
    result_min_ts: datetime | None,
    result_max_ts: datetime | None,
    result_unit: str | None,
    result_status_summary: str | None,
    step_results: dict[str, Any],
    acceptance: list[dict[str, Any]],
    report_path: str | None,
    acceptance_report_path: str | None,
) -> None:
    conn.execute(
        """
        INSERT OR REPLACE INTO log_batch_result (
            batch_id, indicator_code, task_name, result_batch_id, status,
            result_row_count, result_station_count, lineage_row_count,
            result_min_ts, result_max_ts, result_unit, result_status_summary,
            step_results_json, acceptance_json, report_path, acceptance_report_path
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            batch_id,
            indicator_code,
            task_name,
            result_batch_id,
            status,
            result_row_count,
            result_station_count,
            lineage_row_count,
            result_min_ts,
            result_max_ts,
            result_unit,
            result_status_summary,
            json.dumps(step_results, ensure_ascii=False),
            json.dumps(acceptance, ensure_ascii=False),
            report_path,
            acceptance_report_path,
        ],
    )


def upsert_indicator_registration(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str,
    indicator_row: dict[str, Any],
    formula_row: dict[str, Any],
    binding_rows: list[dict[str, Any]],
) -> None:
    indicator_params = [
        indicator_row["indicator_code"],
        indicator_row["indicator_name"],
        indicator_row["business_domain"],
        indicator_row["indicator_category"],
        indicator_row["unit"],
        indicator_row["unit_canonical"],
        indicator_row["sample_freq"],
        indicator_row["aggregation_method"],
        indicator_row["calc_mode"],
        indicator_row["formula_desc"],
        indicator_row["time_granularity"],
        indicator_row["missing_policy"],
        indicator_row["source_system"],
        indicator_row["owner"],
        indicator_row["status"],
        indicator_row["version_no"],
        indicator_row["effective_from"],
        indicator_row["effective_to"],
        indicator_row["quality_gate_policy"],
        batch_id,
    ]
    exists = conn.execute(
        """
        SELECT 1
          FROM cfg_indicator
         WHERE indicator_code = ?
           AND version_no = ?
        """,
        [indicator_row["indicator_code"], indicator_row["version_no"]],
    ).fetchone()
    if exists:
        conn.execute(
            """
            UPDATE cfg_indicator
               SET indicator_name = ?,
                   business_domain = ?,
                   indicator_category = ?,
                   unit = ?,
                   unit_canonical = ?,
                   sample_freq = ?,
                   aggregation_method = ?,
                   calc_mode = ?,
                   formula_desc = ?,
                   time_granularity = ?,
                   missing_policy = ?,
                   source_system = ?,
                   owner = ?,
                   status = ?,
                   effective_from = ?,
                   effective_to = ?,
                   quality_gate_policy = ?,
                   batch_id = ?
             WHERE indicator_code = ?
               AND version_no = ?
            """,
            [
                indicator_row["indicator_name"],
                indicator_row["business_domain"],
                indicator_row["indicator_category"],
                indicator_row["unit"],
                indicator_row["unit_canonical"],
                indicator_row["sample_freq"],
                indicator_row["aggregation_method"],
                indicator_row["calc_mode"],
                indicator_row["formula_desc"],
                indicator_row["time_granularity"],
                indicator_row["missing_policy"],
                indicator_row["source_system"],
                indicator_row["owner"],
                indicator_row["status"],
                indicator_row["effective_from"],
                indicator_row["effective_to"],
                indicator_row["quality_gate_policy"],
                batch_id,
                indicator_row["indicator_code"],
                indicator_row["version_no"],
            ],
        )
    else:
        conn.execute(
            """
            INSERT INTO cfg_indicator (
                indicator_code, indicator_name, business_domain, indicator_category,
                unit, unit_canonical, sample_freq, aggregation_method, calc_mode,
                formula_desc, time_granularity, missing_policy, source_system,
                owner, status, version_no, effective_from, effective_to,
                quality_gate_policy, batch_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            indicator_params,
        )

    formula_exists = conn.execute(
        """
        SELECT 1
          FROM cfg_indicator_formula_version
         WHERE indicator_code = ?
           AND version_no = ?
        """,
        [formula_row["indicator_code"], formula_row["version_no"]],
    ).fetchone()
    if formula_exists:
        conn.execute(
            """
            UPDATE cfg_indicator_formula_version
               SET formula_version_id = ?,
                   calc_mode = ?,
                   formula_expr = ?,
                   missing_policy = ?,
                   quality_gate_policy = ?,
                   lineage_mode = ?,
                   batch_id = ?
             WHERE indicator_code = ?
               AND version_no = ?
            """,
            [
                formula_row["formula_version_id"],
                formula_row["calc_mode"],
                formula_row["formula_expr"],
                formula_row["missing_policy"],
                formula_row["quality_gate_policy"],
                formula_row["lineage_mode"],
                batch_id,
                formula_row["indicator_code"],
                formula_row["version_no"],
            ],
        )
    else:
        conn.execute(
            """
            INSERT INTO cfg_indicator_formula_version (
                formula_version_id, indicator_code, version_no, calc_mode,
                formula_expr, missing_policy, quality_gate_policy, lineage_mode,
                batch_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                formula_row["formula_version_id"],
                formula_row["indicator_code"],
                formula_row["version_no"],
                formula_row["calc_mode"],
                formula_row["formula_expr"],
                formula_row["missing_policy"],
                formula_row["quality_gate_policy"],
                formula_row["lineage_mode"],
                batch_id,
            ],
        )

    latest_binding_rows = conn.execute(
        """
        SELECT
            binding_id, scope_type, scope_key, point_role,
            binding_kind, source_indicator_code, source_scope_type, source_scope_key,
            point_id, hist_table, hist_field, rt_point_id,
            source_unit, canonical_unit, convert_expr,
            binding_priority, mapping_status, evidence_ref
          FROM (
            SELECT
                binding_id, scope_type, scope_key, point_role,
                binding_kind, source_indicator_code, source_scope_type, source_scope_key,
                point_id, hist_table, hist_field, rt_point_id,
                source_unit, canonical_unit, convert_expr,
                binding_priority, mapping_status, evidence_ref,
                ROW_NUMBER() OVER (
                    PARTITION BY scope_type, scope_key, point_role
                    ORDER BY created_at DESC, batch_id DESC, binding_id DESC
                ) AS scope_rank
              FROM cfg_indicator_binding
             WHERE indicator_code = ?
               AND version_no = ?
          ) ranked
         WHERE scope_rank = 1
        """,
        [indicator_row["indicator_code"], indicator_row["version_no"]],
    ).fetchall()
    existing_scope_index = {
        (scope_type, scope_key, point_role): {
            "binding_id": binding_id,
            "scope_type": scope_type,
            "scope_key": scope_key,
            "point_role": point_role,
            "binding_kind": binding_kind,
            "source_indicator_code": source_indicator_code,
            "source_scope_type": source_scope_type,
            "source_scope_key": source_scope_key,
            "point_id": point_id,
            "hist_table": hist_table,
            "hist_field": hist_field,
            "rt_point_id": rt_point_id,
            "source_unit": source_unit,
            "canonical_unit": canonical_unit,
            "convert_expr": convert_expr,
            "binding_priority": binding_priority,
            "mapping_status": mapping_status,
            "evidence_ref": evidence_ref,
        }
        for (
            binding_id,
            scope_type,
            scope_key,
            point_role,
            binding_kind,
            source_indicator_code,
            source_scope_type,
            source_scope_key,
            point_id,
            hist_table,
            hist_field,
            rt_point_id,
            source_unit,
            canonical_unit,
            convert_expr,
            binding_priority,
            mapping_status,
            evidence_ref,
        ) in latest_binding_rows
    }
    desired_scope_keys = set()

    for row in binding_rows:
        scope_key = (row["scope_type"], row["scope_key"], row["point_role"])
        desired_scope_keys.add(scope_key)
        existing = existing_scope_index.get(scope_key)
        if existing is None:
            _insert_binding_row(conn, batch_id=batch_id, binding_row=row)
            continue

        if _binding_signature(existing) == _binding_signature(row):
            continue

        if _binding_is_referenced(conn, existing["binding_id"]):
            _insert_binding_row(conn, batch_id=batch_id, binding_row=row)
        else:
            conn.execute("DELETE FROM cfg_indicator_binding WHERE binding_id = ?", [existing["binding_id"]])
            _insert_binding_row(conn, batch_id=batch_id, binding_row=row, binding_id=row["binding_id"])

    for scope_key, existing in existing_scope_index.items():
        if scope_key in desired_scope_keys:
            continue

        if _binding_is_referenced(conn, existing["binding_id"]):
            if existing["mapping_status"] == "UNMATCHED":
                continue
            _insert_binding_row(
                conn,
                batch_id=batch_id,
                binding_row={
                    "binding_id": existing["binding_id"],
                    "indicator_code": indicator_row["indicator_code"],
                    "version_no": indicator_row["version_no"],
                    "scope_type": existing["scope_type"],
                    "scope_key": existing["scope_key"],
                    "binding_kind": existing["binding_kind"],
                    "source_indicator_code": existing["source_indicator_code"],
                    "source_scope_type": existing["source_scope_type"],
                    "source_scope_key": existing["source_scope_key"],
                    "point_id": existing["point_id"],
                    "point_role": existing["point_role"],
                    "hist_table": existing["hist_table"],
                    "hist_field": existing["hist_field"],
                    "rt_point_id": existing["rt_point_id"],
                    "source_unit": existing["source_unit"],
                    "canonical_unit": existing["canonical_unit"],
                    "convert_expr": existing["convert_expr"],
                    "binding_priority": existing["binding_priority"],
                    "mapping_status": "UNMATCHED",
                    "evidence_ref": existing["evidence_ref"],
                },
            )
            continue

        conn.execute("DELETE FROM cfg_indicator_binding WHERE binding_id = ?", [existing["binding_id"]])


def insert_results(
    conn: duckdb.DuckDBPyConnection,
    *,
    result_rows: list[dict[str, Any]],
    lineage_rows: list[dict[str, Any]],
) -> None:
    conn.executemany(
        """
        INSERT INTO ts_indicator_result (
            result_id, batch_id, binding_id, station_code, indicator_code,
            version_no, scope_type, scope_key, dimension_snapshot_json,
            ts, value, unit, result_status, quality_summary
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            [
                row["result_id"],
                row["batch_id"],
                row["binding_id"],
                row["station_code"],
                row["indicator_code"],
                row["version_no"],
                row["scope_type"],
                row["scope_key"],
                json.dumps(row["dimension_snapshot"], ensure_ascii=False, sort_keys=True),
                row["ts"],
                row["value"],
                row["unit"],
                row["result_status"],
                row["quality_summary"],
            ]
            for row in result_rows
        ],
    )

    conn.executemany(
        """
        INSERT INTO ts_indicator_lineage (
            lineage_id, result_id, batch_id, source_entity_type, source_batch_id, source_result_id,
            source_indicator_code, source_point_id, source_hist_table, source_hist_field,
            source_ts, source_value, source_unit, normalized_value,
            role, transform_expr, applied_formula_fragment
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            [
                row["lineage_id"],
                row["result_id"],
                row["batch_id"],
                row["source_entity_type"],
                row["source_batch_id"],
                row.get("source_result_id"),
                row.get("source_indicator_code"),
                row["source_point_id"],
                row.get("source_hist_table"),
                row.get("source_hist_field"),
                row["source_ts"],
                row["source_value"],
                row["source_unit"],
                row["normalized_value"],
                row["role"],
                row["transform_expr"],
                row["applied_formula_fragment"],
            ]
            for row in lineage_rows
        ],
    )
