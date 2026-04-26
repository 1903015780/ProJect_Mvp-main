#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb

TOOLS_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DB_PATH = PROJECT_ROOT / "data" / "db" / "local.duckdb"
CONFIG_PATH = PROJECT_ROOT / "config" / "point_quality_rules.yaml"
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"

if str(PROJECT_ROOT / "pipeline") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "pipeline"))

from point_quality.loader import get_task_definition, load_config, resolve_task  # noqa: E402
try:
    from .json_safe import dump_json  # noqa: E402
except ImportError:  # pragma: no cover - script entrypoint
    from json_safe import dump_json  # noqa: E402

DETAIL_HEADER_RE = re.compile(
    r"^### \[(?P<rule_id>[^\]]+)\] (?P<rule_name>.+?) — (?P<status>PASS|WARN|ERROR)(?: \((?P<rows>\d+) rows\))?$"
)


def serialize(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    return value


def connect_db() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(DB_PATH), read_only=True)


def fetch_rows(conn: duckdb.DuckDBPyConnection, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    cursor = conn.execute(sql, params)
    columns = [item[0] for item in cursor.description]
    return [{column: serialize(value) for column, value in zip(columns, row)} for row in cursor.fetchall()]


def fetch_one(conn: duckdb.DuckDBPyConnection, sql: str, params: tuple[Any, ...] = ()) -> Any:
    row = conn.execute(sql, params).fetchone()
    if row is None:
        return None
    if len(row) == 1:
        return serialize(row[0])
    return [serialize(item) for item in row]


def table_exists(conn: duckdb.DuckDBPyConnection, table_name: str) -> bool:
    return (
        conn.execute(
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = 'main' AND table_name = ?
            LIMIT 1
            """,
            [table_name],
        ).fetchone()
        is not None
    )


def safe_json_loads(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    try:
        payload = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def load_quality_batches(conn: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    if not table_exists(conn, "log_quality_batch_result"):
        return []

    rows = fetch_rows(
        conn,
        """
        SELECT
            q.batch_id,
            q.task_name,
            q.task_type,
            q.status AS quality_status,
            q.rule_count,
            q.error_rule_count,
            q.warn_rule_count,
            q.pass_rule_count,
            q.hit_row_count,
            q.summary_json,
            q.report_path,
            q.created_at,
            l.status AS run_status,
            l.started_at,
            l.finished_at,
            l.note
        FROM log_quality_batch_result q
        LEFT JOIN log_batch l ON l.batch_id = q.batch_id
        ORDER BY COALESCE(l.started_at, q.created_at) DESC, q.batch_id DESC
        """,
    )

    batches: list[dict[str, Any]] = []
    for row in rows:
        summary = safe_json_loads(row.get("summary_json"))
        counts = summary.get("counts", {})
        task_summary = summary.get("task", {})
        management_summary = summary.get("managementSummary", {})
        batches.append(
            {
                "batchId": row["batch_id"],
                "taskName": row["task_name"],
                "taskDisplayName": task_summary.get("displayName"),
                "taskType": row["task_type"],
                "taskTypeLabel": task_summary.get("taskTypeLabel"),
                "runStatus": row.get("run_status") or "SUCCESS",
                "qualityStatus": row["quality_status"],
                "startedAt": row.get("started_at"),
                "finishedAt": row.get("finished_at"),
                "note": row.get("note"),
                "ruleCount": int(row.get("rule_count") or counts.get("ruleCount") or 0),
                "errorRuleCount": int(row.get("error_rule_count") or counts.get("errorRuleCount") or 0),
                "warnRuleCount": int(row.get("warn_rule_count") or counts.get("warnRuleCount") or 0),
                "passRuleCount": int(row.get("pass_rule_count") or counts.get("passRuleCount") or 0),
                "hitRowCount": int(row.get("hit_row_count") or counts.get("hitRowCount") or 0),
                "reportPath": row.get("report_path"),
                "createdAt": row.get("created_at"),
                "summary": summary,
                "managementSummary": management_summary,
            }
        )
    return batches


def task_type_payloads(cfg: dict[str, Any], tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    task_type_defs = cfg.get("task_types", {})
    for task_type, meta in task_type_defs.items():
        scoped = [task for task in tasks if task["taskType"] == task_type]
        items.append(
            {
                "key": task_type,
                "displayName": meta.get("display_name", task_type),
                "summary": meta.get("summary", ""),
                "taskCount": len(scoped),
                "executableCount": sum(1 for task in scoped if task["enabledForExecution"]),
                "latestBatchAt": max(
                    (task["latestStartedAt"] for task in scoped if task["latestStartedAt"]),
                    default=None,
                ),
            }
        )
    return items


def legacy_report_path(task_name: str) -> Path:
    return OUTPUT_DIR / f"point_quality_report__{task_name}.md"


def read_report_text(report_path: str | None) -> str | None:
    if not report_path:
        return None
    path = Path(report_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8")


def build_management_summary(
    *,
    status: str,
    counts: dict[str, Any],
    report_path: str | None,
    generated_at: str | None,
    source: str,
) -> dict[str, Any]:
    error_count = int(counts.get("errorRuleCount") or 0)
    warn_count = int(counts.get("warnRuleCount") or 0)
    headline = "全部规则通过。"
    recommendation = "当前未发现阻塞项，可继续治理或验收动作。"
    if status == "ERROR":
        headline = f"发现 {error_count} 条 ERROR，另有 {warn_count} 条 WARN。"
        recommendation = "建议先修复 ERROR 项，再继续验收或接入动作。"
    elif status == "WARN":
        headline = f"未发现 ERROR，但存在 {warn_count} 条 WARN。"
        recommendation = "建议在进入正式验收前复核 WARN 项。"
    elif status == "SHOWCASE":
        headline = "这是一个展示实例任务，当前不接入执行。"
        recommendation = "用于对齐命名规范类任务的治理结构和报告版式。"
    return {
        "status": status,
        "headline": headline,
        "recommendation": recommendation,
        "reportPath": report_path,
        "generatedAt": generated_at,
        "source": source,
    }


def infer_status_from_rule_rows(rules: list[dict[str, Any]]) -> str:
    statuses = {rule.get("status") for rule in rules}
    if "ERROR" in statuses:
        return "ERROR"
    if "WARN" in statuses:
        return "WARN"
    return "PASS"


def parse_summary_table(lines: list[str], start_index: int) -> tuple[list[dict[str, Any]], int]:
    layer_rows: list[dict[str, Any]] = []
    index = start_index
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            break
        if line.startswith("| Layer |") or line.startswith("|-------|"):
            index += 1
            continue
        if not line.startswith("|"):
            break
        parts = [part.strip() for part in line.strip("|").split("|")]
        if len(parts) >= 5:
            layer_rows.append(
                {
                    "layer": parts[0],
                    "ruleCount": int(parts[1] or 0),
                    "errorRuleCount": int(parts[2] or 0),
                    "warnRuleCount": int(parts[3] or 0),
                    "passRuleCount": int(parts[4] or 0),
                }
            )
        index += 1
    return layer_rows, index


def parse_markdown_table(lines: list[str], start_index: int) -> tuple[list[dict[str, Any]], int]:
    if start_index + 1 >= len(lines):
        return [], start_index
    header_line = lines[start_index].strip()
    separator_line = lines[start_index + 1].strip()
    if not header_line.startswith("|") or not separator_line.startswith("|"):
        return [], start_index
    headers = [part.strip() for part in header_line.strip("|").split("|")]
    index = start_index + 2
    rows: list[dict[str, Any]] = []
    while index < len(lines):
        line = lines[index].strip()
        if not line or not line.startswith("|"):
            break
        values = [part.strip() for part in line.strip("|").split("|")]
        rows.append({header: values[idx] if idx < len(values) else "" for idx, header in enumerate(headers)})
        index += 1
    return rows, index


def parse_legacy_report(report_path: Path, task: dict[str, Any]) -> dict[str, Any]:
    content = report_path.read_text(encoding="utf-8")
    lines = content.splitlines()
    generated_at = None
    task_name = task["name"]
    batch_id = None
    layer_summary: list[dict[str, Any]] = []
    rules: list[dict[str, Any]] = []
    rule_meta = task.get("rule_meta") or {}

    index = 0
    while index < len(lines):
        line = lines[index].rstrip()
        if line.startswith("Generated: "):
            generated_at = line.split("Generated: ", 1)[1].strip()
        elif line.startswith("Task: "):
            task_name = line.split("Task: ", 1)[1].strip()
        elif line.startswith("Batch: "):
            batch_id = line.split("Batch: ", 1)[1].strip()
        elif line == "## Summary":
            layer_summary, index = parse_summary_table(lines, index + 1)
            continue
        elif line.startswith("### ["):
            match = DETAIL_HEADER_RE.match(line)
            if match:
                rule_id = match.group("rule_id")
                status = match.group("status")
                rule_payload = {
                    "ruleId": rule_id,
                    "ruleName": match.group("rule_name"),
                    "displayName": rule_meta.get(rule_id, {}).get("display_name", match.group("rule_name")),
                    "businessPurpose": rule_meta.get(rule_id, {}).get("business_purpose", ""),
                    "decisionImpact": rule_meta.get(rule_id, {}).get("decision_impact", ""),
                    "layer": rule_meta.get(rule_id, {}).get("layer"),
                    "severity": rule_meta.get(rule_id, {}).get("severity", status),
                    "status": status,
                    "rowCount": int(match.group("rows") or 0),
                    "message": "",
                    "sampleRows": [],
                }
                next_index = index + 1
                if next_index < len(lines) and lines[next_index].startswith("_") and lines[next_index].endswith("_"):
                    rule_payload["message"] = lines[next_index].strip("_")
                    next_index += 1
                sample_rows, next_index = parse_markdown_table(lines, next_index)
                rule_payload["sampleRows"] = sample_rows[:20]
                if not rule_payload["rowCount"] and sample_rows:
                    rule_payload["rowCount"] = len(sample_rows)
                rules.append(rule_payload)
                index = next_index
                continue
        index += 1

    counts = {
        "ruleCount": len(rules),
        "errorRuleCount": sum(1 for rule in rules if rule["status"] == "ERROR"),
        "warnRuleCount": sum(1 for rule in rules if rule["status"] == "WARN"),
        "passRuleCount": sum(1 for rule in rules if rule["status"] == "PASS"),
        "hitRowCount": sum(int(rule["rowCount"] or 0) for rule in rules),
    }
    status = infer_status_from_rule_rows(rules)
    management_summary = build_management_summary(
        status=status,
        counts=counts,
        report_path=str(report_path),
        generated_at=generated_at,
        source="legacy_snapshot",
    )
    return {
        "source": "legacy_snapshot",
        "task": {
            "name": task_name,
            "displayName": task.get("display_name", task_name),
            "taskType": task.get("task_type"),
            "taskTypeLabel": (task.get("task_type_meta") or {}).get("display_name"),
        },
        "batchId": batch_id,
        "generatedAt": generated_at,
        "status": status,
        "counts": counts,
        "managementSummary": management_summary,
        "layerSummary": layer_summary,
        "rules": rules,
        "rawMarkdown": content,
        "reportPath": str(report_path),
    }


def build_showcase_template(task: dict[str, Any], rules: list[dict[str, Any]]) -> dict[str, Any]:
    layer_summary: dict[str, dict[str, Any]] = {}
    for rule in rules:
        payload = layer_summary.setdefault(
            rule["layer"],
            {
                "layer": rule["layer"],
                "ruleCount": 0,
                "errorRuleCount": 0,
                "warnRuleCount": 0,
                "passRuleCount": 0,
            },
        )
        payload["ruleCount"] += 1

    rule_items = [
        {
            "ruleId": rule["id"],
            "ruleName": rule["name"],
            "displayName": rule.get("display_name", rule["name"]),
            "businessPurpose": rule.get("business_purpose", ""),
            "decisionImpact": rule.get("decision_impact", ""),
            "layer": rule["layer"],
            "severity": rule["severity"],
            "status": "未执行",
            "rowCount": 0,
            "message": "展示实例任务，当前不接入执行引擎。",
            "sampleRows": [],
        }
        for rule in rules
    ]
    counts = {
        "ruleCount": len(rule_items),
        "errorRuleCount": 0,
        "warnRuleCount": 0,
        "passRuleCount": 0,
        "hitRowCount": 0,
    }
    management_summary = build_management_summary(
        status="SHOWCASE",
        counts=counts,
        report_path=None,
        generated_at=None,
        source="showcase_template",
    )
    return {
        "source": "showcase_template",
        "task": {
            "name": task["name"],
            "displayName": task.get("display_name", task["name"]),
            "taskType": task.get("task_type"),
            "taskTypeLabel": (task.get("task_type_meta") or {}).get("display_name"),
        },
        "batchId": None,
        "generatedAt": None,
        "status": "SHOWCASE",
        "counts": counts,
        "managementSummary": management_summary,
        "layerSummary": [layer_summary[key] for key in sorted(layer_summary)],
        "rules": rule_items,
        "rawMarkdown": None,
        "reportPath": None,
    }


def build_report_example(task: dict[str, Any], rules: list[dict[str, Any]], latest_batch: dict[str, Any] | None) -> dict[str, Any] | None:
    if latest_batch and latest_batch.get("summary"):
        summary = latest_batch["summary"]
        summary["source"] = "persisted"
        summary["rawMarkdown"] = read_report_text(latest_batch.get("reportPath"))
        summary["reportPath"] = latest_batch.get("reportPath")
        return summary

    legacy_path = legacy_report_path(task["name"])
    if legacy_path.exists():
        return parse_legacy_report(legacy_path, task)

    if not task.get("enabled_for_execution", True):
        return build_showcase_template(task, rules)
    return None


def build_task_summary(
    *,
    cfg: dict[str, Any],
    task_name: str,
    latest_batch: dict[str, Any] | None,
) -> dict[str, Any]:
    task = get_task_definition(cfg, task_name)
    rules = resolve_task(cfg, task_name, require_executable=False)
    task_type_meta = task.get("task_type_meta") or {}
    legacy_path = legacy_report_path(task_name)
    report_example = build_report_example(task, rules, latest_batch)
    management_summary = None
    if report_example:
        management_summary = report_example.get("managementSummary")
    return {
        "name": task_name,
        "displayName": task.get("display_name", task_name),
        "description": task.get("description", ""),
        "taskType": task.get("task_type"),
        "taskTypeLabel": task_type_meta.get("display_name"),
        "taskTypeSummary": task_type_meta.get("summary"),
        "enabledForExecution": bool(task.get("enabled_for_execution", True)),
        "decisionSummary": task.get("decision_summary", ""),
        "reportMode": task.get("report_mode", "batch_or_legacy"),
        "ruleCount": len(rules),
        "latestBatchId": latest_batch.get("batchId") if latest_batch else None,
        "latestStartedAt": latest_batch.get("startedAt") if latest_batch else None,
        "latestRunStatus": latest_batch.get("runStatus") if latest_batch else None,
        "latestQualityStatus": latest_batch.get("qualityStatus") if latest_batch else (report_example or {}).get("status"),
        "latestReportPath": latest_batch.get("reportPath") if latest_batch else (report_example or {}).get("reportPath"),
        "latestReportSource": report_example.get("source") if report_example else None,
        "legacyReportAvailable": legacy_path.exists(),
        "managementSummary": management_summary,
    }


def overview_payload(conn: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    cfg = load_config(CONFIG_PATH)
    batches = load_quality_batches(conn)
    latest_by_task: dict[str, dict[str, Any]] = {}
    for batch in batches:
        latest_by_task.setdefault(batch["taskName"], batch)

    tasks = [
        build_task_summary(cfg=cfg, task_name=task_name, latest_batch=latest_by_task.get(task_name))
        for task_name in cfg.get("tasks", {})
    ]
    task_types = task_type_payloads(cfg, tasks)
    sample_reports = []
    for task in tasks:
        if task["latestReportSource"]:
            sample_reports.append(
                {
                    "taskName": task["name"],
                    "taskDisplayName": task["displayName"],
                    "source": task["latestReportSource"],
                    "status": task["latestQualityStatus"],
                    "latestBatchId": task["latestBatchId"],
                    "reportPath": task["latestReportPath"],
                }
            )

    return {
        "pageStats": {
            "taskTypes": len(task_types),
            "taskCount": len(tasks),
            "executableTaskCount": sum(1 for task in tasks if task["enabledForExecution"]),
            "showcaseTaskCount": sum(1 for task in tasks if not task["enabledForExecution"]),
            "recentRiskBatchCount": sum(1 for batch in batches if batch["qualityStatus"] in {"ERROR", "WARN"}),
            "reportSampleCount": len(sample_reports),
            "latestBatch": batches[0] if batches else None,
        },
        "taskTypes": task_types,
        "tasks": tasks,
        "recentBatches": batches[:8],
        "sampleReports": sample_reports[:6],
    }


def task_detail_payload(conn: duckdb.DuckDBPyConnection, task_name: str) -> dict[str, Any]:
    cfg = load_config(CONFIG_PATH)
    task = get_task_definition(cfg, task_name)
    task["rule_meta"] = {rule["id"]: rule for rule in cfg.get("rules", [])}
    rules = resolve_task(cfg, task_name, require_executable=False)
    batches = [batch for batch in load_quality_batches(conn) if batch["taskName"] == task_name]
    latest_batch = batches[0] if batches else None
    report_example = build_report_example(task, rules, latest_batch)
    task_summary = build_task_summary(cfg=cfg, task_name=task_name, latest_batch=latest_batch)
    return {
        "task": task_summary,
        "managementSummary": report_example.get("managementSummary") if report_example else None,
        "latestBatch": latest_batch,
        "recentBatches": batches[:8],
        "rules": [
            {
                "id": rule["id"],
                "name": rule["name"],
                "displayName": rule.get("display_name", rule["name"]),
                "layer": rule["layer"],
                "severity": rule["severity"],
                "check": rule["check"],
                "target": rule.get("target"),
                "businessPurpose": rule.get("business_purpose", ""),
                "decisionImpact": rule.get("decision_impact", ""),
            }
            for rule in rules
        ],
        "reportExample": report_example,
    }


def batch_detail_payload(conn: duckdb.DuckDBPyConnection, batch_id: str) -> dict[str, Any]:
    cfg = load_config(CONFIG_PATH)
    batches = load_quality_batches(conn)
    batch = next((item for item in batches if item["batchId"] == batch_id), None)
    if not batch:
        raise KeyError(batch_id)
    task = get_task_definition(cfg, batch["taskName"])
    task_summary = build_task_summary(cfg=cfg, task_name=batch["taskName"], latest_batch=batch)
    summary = batch.get("summary") or {}
    return {
        "batch": batch,
        "task": task_summary,
        "managementSummary": summary.get("managementSummary") or batch.get("managementSummary"),
        "engineerDetails": {
            "layerSummary": summary.get("layerSummary", []),
            "rules": summary.get("rules", []),
        },
        "rawReportMarkdown": read_report_text(batch.get("reportPath")),
        "reportPath": batch.get("reportPath"),
        "taskMeta": {
            "displayName": task.get("display_name", task["name"]),
            "decisionSummary": task.get("decision_summary", ""),
        },
    }


def resolve_payload(action: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    args = args or {}
    conn = connect_db()
    try:
        if action == "overview":
            return overview_payload(conn)
        if action == "task-detail":
            task_name = args.get("taskName")
            if not task_name:
                raise ValueError("Missing taskName.")
            return task_detail_payload(conn, task_name)
        if action == "batch-detail":
            batch_id = args.get("batchId")
            if not batch_id:
                raise ValueError("Missing batchId.")
            return batch_detail_payload(conn, batch_id)
        raise ValueError(f"unknown action: {action}")
    finally:
        conn.close()


def api_response(action: str, args: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
    args = args or {}
    try:
        return 200, resolve_payload(action, args)
    except KeyError as exc:
        target = args.get("taskName") or args.get("batchId") or exc.args[0]
        return 404, {"message": f'Unknown quality resource "{target}".'}
    except ValueError as exc:
        return 400, {"message": str(exc)}
    except Exception as exc:
        detail = str(exc)
        if action == "overview":
            return 500, {"message": "Failed to read quality overview from DuckDB.", "detail": detail}
        if action == "task-detail":
            return 500, {
                "message": f'Failed to read task "{args.get("taskName", "")}" from DuckDB.',
                "detail": detail,
            }
        return 500, {
            "message": f'Failed to read batch "{args.get("batchId", "")}" from DuckDB.',
            "detail": detail,
        }


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("usage: quality_api.py <overview|task-detail|batch-detail> [json-args]")

    action = sys.argv[1]
    args = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    payload = resolve_payload(action, args)
    dump_json(payload, sys.stdout)


if __name__ == "__main__":
    main()
