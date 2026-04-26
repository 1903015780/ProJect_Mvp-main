"""13_validate_point_quality 的 CLI 入口。"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import duckdb

from . import handlers as _handlers_pkg  # noqa: F401 触发注册
from .context import RuleContext, RuleResult, Severity
from .handlers import get as get_handler
from .loader import TaskError, get_task_definition, list_tasks, load_config, resolve_task
from .persist import (
    batch_result_status,
    build_batch_summary,
    count_status,
    finish_batch,
    next_batch_id,
    start_batch,
    upsert_quality_batch_result,
    write_results,
)
from .report import render

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "config" / "point_quality_rules.yaml"
DEFAULT_DB = REPO_ROOT / "data" / "db" / "local.duckdb"


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        cfg = load_config(Path(args.config))
    except TaskError as e:
        print(f"[ERROR] 配置错误: {e}", file=sys.stderr)
        return 2

    if args.list_tasks:
        for name, desc, n_rules, n_over in list_tasks(cfg):
            tail = f"[{n_rules} rules" + (f", {n_over} overrides]" if n_over else "]")
            print(f"  {name:<22} {desc:<44} {tail}")
        return 0

    try:
        rules = resolve_task(cfg, args.task)
    except TaskError as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        return 2

    task = get_task_definition(cfg, args.task)
    task["rule_meta"] = {rule["id"]: rule for rule in cfg.get("rules", [])}

    if args.dry_run:
        print(f"Task: {args.task}")
        print("Rules to execute (in order):")
        for r in rules:
            print(f"  [{r['id']}] {r['severity']:<5} {r['name']}")
        print("No execution performed.")
        return 0

    conn = duckdb.connect(str(args.db_path))
    batch_id = next_batch_id(conn)
    source_file = _resolve_xlsx(args.xlsx) if args.xlsx else None
    start_batch(
        conn,
        batch_id,
        source_file=source_file,
        note=f"task={args.task}; task_type={task.get('task_type')}",
    )
    ctx_base = dict(conn=conn, repo_root=REPO_ROOT, batch_id=batch_id)

    if source_file:
        for rule in rules:
            if not rule.get("source_file") or rule["source_file"] == "placeholder.xlsx":
                rule["source_file"] = source_file
                rule.setdefault("sheet", args.sheet)

    results: list[RuleResult] = []
    try:
        for rule in rules:
            try:
                handler = get_handler(rule["check"])
                res = handler(RuleContext(rule=rule, **ctx_base))
            except Exception as e:   # handler 兜底，单条失败不阻断其他规则
                res = RuleResult(
                    rule_id=rule["id"], rule_name=rule.get("name", ""),
                    layer=rule["layer"], severity=Severity(rule["severity"]),
                    status=Severity.ERROR, message=f"handler exception: {e}",
                )
            results.append(res)
            write_results(conn, batch_id, res)
            print(f"[{res.rule_id}] {res.status.value}"
                  + (f" ({res.row_count} rows) → see report" if res.status != Severity.PASS else ""))

        output_dir = REPO_ROOT / "data" / "output"
        report_path = output_dir / f"point_quality_report__{args.task}__{batch_id}.md"
        legacy_report_path = output_dir / f"point_quality_report__{args.task}.md"
        render(
            args.task,
            batch_id,
            results,
            report_path,
            task_display_name=task.get("display_name"),
            task_type_label=(task.get("task_type_meta") or {}).get("display_name"),
        )
        if report_path != legacy_report_path:
            shutil.copyfile(report_path, legacy_report_path)

        summary = build_batch_summary(
            task=task,
            results=results,
            report_path=str(report_path),
        )
        quality_status = batch_result_status(results)
        upsert_quality_batch_result(
            conn,
            batch_id=batch_id,
            task=task,
            status=quality_status,
            report_path=str(report_path),
            summary=summary,
        )
        total, ok, err = count_status(results)
        finish_batch(conn, batch_id, total=total, ok=ok, err=err, status="SUCCESS")
        print(f"Report: {report_path}")
        return 0   # 全部报告不中断
    except Exception as exc:
        total, ok, err = count_status(results)
        finish_batch(
            conn,
            batch_id,
            total=total,
            ok=ok,
            err=err or 1,
            status="FAILED",
        )
        print(f"[ERROR] 质量检核批次失败: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="测点质量检核批处理")
    p.add_argument("--task", default="default")
    p.add_argument("--list-tasks", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--config", default=str(DEFAULT_CONFIG))
    p.add_argument("--db-path", default=str(DEFAULT_DB))
    p.add_argument("--xlsx", help="时序 xlsx 路径（注入到缺 source_file 或带 placeholder 的规则，D 层必填）")
    p.add_argument("--sheet", default="sheet1", help="--xlsx 对应 sheet 名（默认 sheet1）")
    return p.parse_args(argv)


def _resolve_xlsx(path_str: str) -> str:
    """接受绝对路径或 repo 相对路径，返回规则内用的 repo 相对字符串。"""
    p = Path(path_str)
    if not p.is_absolute():
        p = REPO_ROOT / p
    if not p.exists():
        raise SystemExit(f"[ERROR] --xlsx 文件不存在: {p}")
    try:
        return str(p.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(p.resolve())


if __name__ == "__main__":
    raise SystemExit(main())
