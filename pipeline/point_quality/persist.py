"""持久化工具：log_batch + ts_quality_result 写入 + check_id 生成。

使用方式（见 cli.py）：
    from .persist import start_batch, finish_batch, write_results, make_check_id

    conn = duckdb.connect(db_path, read_only=False)
    start_batch(conn, batch_id, note="task=stage3_raw_value_check")
    for rule in rules:
        result = handler(ctx)
        write_results(conn, batch_id, result)
    finish_batch(conn, batch_id, total=N, ok=O, err=E)

check_id 规则：
  时序规则：{batch_id}-{rule_id}-{point_id}-{ts_epoch}
  非时序：   {batch_id}-{rule_id}-{row_hash}
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime
from typing import Any

import duckdb

from .context import RuleResult, Severity

BATCH_TYPE = "QUALITY_CHECK"


def sanitize_json_value(value: Any) -> Any:
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        if math.isnan(value):
            return "NaN"
        return "Infinity" if value > 0 else "-Infinity"
    if isinstance(value, dict):
        return {key: sanitize_json_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [sanitize_json_value(item) for item in value]
    if isinstance(value, tuple):
        return [sanitize_json_value(item) for item in value]
    return value


def make_check_id(
    batch_id: str,
    rule_id: str,
    *,
    point_id: str | None = None,
    ts: datetime | None = None,
    row_payload: dict[str, Any] | None = None,
) -> str:
    """生成 ts_quality_result.check_id。时序优先；否则用 row_payload 的稳定哈希。"""
    if point_id and ts is not None:
        ts_epoch = int(ts.timestamp())
        return f"{batch_id}-{rule_id}-{point_id}-{ts_epoch}"
    if row_payload is not None:
        blob = json.dumps(row_payload, sort_keys=True, default=str).encode()
        digest = hashlib.sha1(blob).hexdigest()[:12]
        return f"{batch_id}-{rule_id}-{digest}"
    raise ValueError(
        f"check_id 无法生成：rule_id={rule_id} 既无 (point_id, ts) 也无 row_payload"
    )


def start_batch(
    conn: duckdb.DuckDBPyConnection,
    batch_id: str,
    *,
    source_file: str | None = None,
    station_codes: str | None = None,
    indicator_codes: str | None = None,
    note: str | None = None,
) -> None:
    """写入 log_batch RUNNING 记录。必须在任何数据行写入之前调用（CLAUDE.md 规则）。"""
    conn.execute(
        """
        INSERT INTO log_batch
            (batch_id, run_id, batch_type, source_file,
             station_codes, indicator_codes, started_at, status, note)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'RUNNING', ?)
        """,
        [batch_id, batch_id, BATCH_TYPE, source_file,
         station_codes, indicator_codes, datetime.utcnow(), note],
    )


def finish_batch(
    conn: duckdb.DuckDBPyConnection,
    batch_id: str,
    *,
    total: int,
    ok: int,
    err: int,
    status: str = "SUCCESS",
) -> None:
    """收尾 log_batch：写 finished_at / 计数 / status。"""
    conn.execute(
        """
        UPDATE log_batch
           SET finished_at = ?, status = ?,
               total_points = ?, ok_count = ?, err_count = ?
         WHERE batch_id = ?
        """,
        [datetime.utcnow(), status, total, ok, err, batch_id],
    )


def write_results(
    conn: duckdb.DuckDBPyConnection,
    batch_id: str,
    result: RuleResult,
) -> int:
    """把 result.persist_rows 写入 ts_quality_result。返回写入行数。

    persist_rows 每项必填：station_code, indicator_code, check_result, check_detail
    可选：point_id, ts (datetime), raw_value
    """
    if not result.persist_rows:
        return 0

    payload = []
    for row in result.persist_rows:
        station = row.get("station_code")
        indicator = row.get("indicator_code")
        if not station or not indicator:
            raise ValueError(
                f"persist_row 缺 station_code / indicator_code，rule_id={result.rule_id}, row={row}"
            )
        check_result = row.get("check_result", result.status.value)
        point_id = row.get("point_id")
        ts = row.get("ts")
        check_id = make_check_id(
            batch_id, result.rule_id,
            point_id=point_id, ts=ts,
            row_payload=row if not (point_id and ts) else None,
        )
        payload.append([
            check_id, batch_id, station, indicator,
            point_id, ts, result.rule_id, check_result,
            row.get("check_detail", ""), row.get("raw_value"),
        ])

    conn.executemany(
        """
        INSERT INTO ts_quality_result
            (check_id, batch_id, station_code, indicator_code,
             point_id, ts, check_rule, check_result, check_detail, raw_value)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        payload,
    )
    return len(payload)


def count_status(results: list[RuleResult]) -> tuple[int, int, int]:
    """返回 (total, ok, err) — 给 finish_batch 用。total = 规则条数，非行数。"""
    total = len(results)
    ok = sum(1 for r in results if r.status == Severity.PASS)
    err = sum(1 for r in results if r.status == Severity.ERROR)
    return total, ok, err


def next_batch_id(
    conn: duckdb.DuckDBPyConnection,
    *,
    suffix: str = "PQC",
) -> str:
    run_id = f"RUN-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    candidate = f"{run_id}-{suffix}"
    serial = 1
    while conn.execute("SELECT 1 FROM log_batch WHERE batch_id = ?", [candidate]).fetchone():
        serial += 1
        candidate = f"{run_id}-{suffix}-{serial}"
    return candidate


def batch_result_status(results: list[RuleResult]) -> str:
    if any(r.status == Severity.ERROR for r in results):
        return Severity.ERROR.value
    if any(r.status == Severity.WARN for r in results):
        return Severity.WARN.value
    return Severity.PASS.value


def build_batch_summary(
    *,
    task: dict[str, Any],
    results: list[RuleResult],
    report_path: str | None = None,
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    generated_at = generated_at or datetime.utcnow()
    counts = {
        "ruleCount": len(results),
        "errorRuleCount": sum(1 for r in results if r.status == Severity.ERROR),
        "warnRuleCount": sum(1 for r in results if r.status == Severity.WARN),
        "passRuleCount": sum(1 for r in results if r.status == Severity.PASS),
        "hitRowCount": sum(r.row_count for r in results),
    }
    layers: dict[str, dict[str, int]] = {}
    rule_items: list[dict[str, Any]] = []
    for result in results:
        layer_payload = layers.setdefault(
            result.layer,
            {
                "layer": result.layer,
                "ruleCount": 0,
                "errorRuleCount": 0,
                "warnRuleCount": 0,
                "passRuleCount": 0,
            },
        )
        layer_payload["ruleCount"] += 1
        if result.status == Severity.ERROR:
            layer_payload["errorRuleCount"] += 1
        elif result.status == Severity.WARN:
            layer_payload["warnRuleCount"] += 1
        else:
            layer_payload["passRuleCount"] += 1

        rule_meta = (task.get("rule_meta") or {}).get(result.rule_id, {})
        rule_items.append(
            {
                "ruleId": result.rule_id,
                "ruleName": result.rule_name,
                "displayName": rule_meta.get("display_name", result.rule_name),
                "businessPurpose": rule_meta.get("business_purpose", ""),
                "decisionImpact": rule_meta.get("decision_impact", ""),
                "layer": result.layer,
                "severity": result.severity.value,
                "status": result.status.value,
                "rowCount": result.row_count,
                "message": result.message,
                "sampleRows": result.sample_rows[:20],
            }
        )

    status = batch_result_status(results)
    headline = "全部规则通过。"
    recommendation = "当前任务未发现阻塞项，可继续后续治理或验收动作。"
    if status == Severity.ERROR.value:
        headline = (
            f"发现 {counts['errorRuleCount']} 条 ERROR，另有 {counts['warnRuleCount']} 条 WARN。"
        )
        recommendation = "建议先修复 ERROR 项，再继续验收或接入动作。"
    elif status == Severity.WARN.value:
        headline = f"未发现 ERROR，但存在 {counts['warnRuleCount']} 条 WARN。"
        recommendation = "建议复核 WARN 项，并在进入正式验收前收敛口径。"

    return {
        "generatedAt": generated_at.isoformat() + "Z",
        "task": {
            "name": task.get("name"),
            "displayName": task.get("display_name", task.get("name")),
            "description": task.get("description", ""),
            "taskType": task.get("task_type"),
            "taskTypeLabel": (task.get("task_type_meta") or {}).get("display_name"),
            "decisionSummary": task.get("decision_summary", ""),
            "enabledForExecution": bool(task.get("enabled_for_execution", True)),
            "reportMode": task.get("report_mode", "batch_or_legacy"),
        },
        "counts": counts,
        "status": status,
        "managementSummary": {
            "status": status,
            "headline": headline,
            "recommendation": recommendation,
            "reportPath": report_path,
        },
        "layerSummary": [layers[key] for key in sorted(layers)],
        "rules": rule_items,
    }


def upsert_quality_batch_result(
    conn: duckdb.DuckDBPyConnection,
    *,
    batch_id: str,
    task: dict[str, Any],
    status: str,
    report_path: str | None,
    summary: dict[str, Any],
) -> None:
    summary = sanitize_json_value(summary)
    counts = summary.get("counts", {})
    conn.execute(
        """
        INSERT OR REPLACE INTO log_quality_batch_result (
            batch_id, task_name, task_type, status, rule_count,
            error_rule_count, warn_rule_count, pass_rule_count, hit_row_count,
            summary_json, report_path
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            batch_id,
            task.get("name"),
            task.get("task_type"),
            status,
            counts.get("ruleCount"),
            counts.get("errorRuleCount"),
            counts.get("warnRuleCount"),
            counts.get("passRuleCount"),
            counts.get("hitRowCount"),
            json.dumps(summary, ensure_ascii=False, allow_nan=False),
            report_path,
        ],
    )
