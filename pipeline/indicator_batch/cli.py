"""TRD-001 指标批处理 CLI。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .loader import TaskError, list_tasks, load_config, resolve_task
from .service import (
    DEFAULT_DB,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_SOURCE_FILE,
    IndicatorBatchError,
    connect_db,
    doctor,
    execute_task,
    parse_dt,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "config" / "indicator_tasks.yaml"


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.doctor:
        try:
            checks = doctor(
                db_path=args.db_path,
                config_path=Path(args.config),
                source_file=args.source_file,
            )
        except IndicatorBatchError as exc:
            _print_error(exc.code, exc.message, exc.fix)
            return 1
        except Exception as exc:  # pragma: no cover - 兜底防止启动期 traceback
            _print_error(
                "IND-DOCTOR-FAILED",
                f"环境自检失败: {exc}",
                "检查当前虚拟环境、数据库路径和配置文件后重试。",
            )
            return 1
        has_fail = False
        for item in checks:
            print(f"[{item['status']}] {item['name']}: {item['detail']}")
            if item["status"] == "FAIL":
                print(f"        fix: {item['fix']}")
                has_fail = True
            elif item["status"] == "WARN":
                print(f"        note: {item['fix']}")
        return 1 if has_fail else 0

    try:
        cfg = load_config(Path(args.config))
    except TaskError as exc:
        _print_error(exc.code, exc.message, exc.fix)
        return 2

    if args.list_tasks:
        for name, desc, n_steps in list_tasks(cfg):
            print(f"  {name:<12} {desc:<40} [{n_steps} steps]")
        return 0

    try:
        task = resolve_task(cfg, args.task)
    except TaskError as exc:
        _print_error(exc.code, exc.message, exc.fix)
        return 2

    try:
        range_from = parse_dt(args.from_ts)
        range_to = parse_dt(args.to_ts)
    except ValueError as exc:
        _print_error(
            "IND-TIME-INVALID",
            f"时间参数不是合法 ISO 格式: {exc}",
            "使用类似 2024-12-09T11:40:00 的格式传入 --from / --to。",
        )
        return 2

    if args.dry_run:
        print(f"Task: {task['name']}")
        print(f"Description: {task['description']}")
        print(f"Steps: {', '.join(task['steps'])}")
        print(f"Range: {range_from or 'MIN'} -> {range_to or 'MAX'}")
        try:
            checks = doctor(
                db_path=args.db_path,
                config_path=Path(args.config),
                source_file=args.source_file,
            )
        except IndicatorBatchError as exc:
            _print_error(exc.code, exc.message, exc.fix)
            return 1
        except Exception as exc:  # pragma: no cover - 兜底防止启动期 traceback
            _print_error(
                "IND-DRYRUN-FAILED",
                f"dry-run 预检失败: {exc}",
                "检查当前虚拟环境、数据库路径和配置文件后重试。",
            )
            return 1
        print("Preflight:")
        for item in checks:
            print(f"  [{item['status']}] {item['name']}: {item['detail']}")
        print("No execution performed.")
        return 0

    try:
        conn = connect_db(args.db_path)
    except IndicatorBatchError as exc:
        _print_error(exc.code, exc.message, exc.fix)
        return 1
    try:
        result = execute_task(
            conn,
            task_name=task["name"],
            steps=task["steps"],
            db_path=Path(args.db_path),
            output_dir=Path(args.output_dir),
            source_file=Path(args.source_file),
            range_from=range_from,
            range_to=range_to,
            verify_batch_id=args.batch_id,
        )
    except IndicatorBatchError as exc:
        _print_error(exc.code, exc.message, exc.fix)
        return 1
    finally:
        conn.close()
    print(f"Task: {task['name']}")
    print(f"Batch: {result['batch_id']}")
    for step in task["steps"]:
        detail = result["step_results"].get(step, {})
        print(f"  [{detail.get('status', 'SKIP')}] {step}: {detail.get('detail', '')}")
    report_path = result.get("report_path") or str(Path(args.output_dir) / f"indicator_batch_report__{task['name']}.md")
    print(f"Report: {report_path}")
    if result["acceptance"]:
        acceptance_path = result.get("acceptance_report_path") or str(
            Path(args.output_dir) / "indicator_acceptance_report__trd001.md"
        )
        print(f"Acceptance: {acceptance_path}")
    return 0


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="TRD-001 指标批处理",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例:\n"
            "  python3 pipeline/20_indicator_batch.py --list-tasks\n"
            "  python3 pipeline/20_indicator_batch.py --doctor\n"
            "  python3 pipeline/20_indicator_batch.py --task demo\n"
            "  python3 pipeline/20_indicator_batch.py --task demo_h1\n"
            "  python3 pipeline/20_indicator_batch.py --task backfill "
            "--from 2024-12-09T11:40:00 --to 2024-12-11T17:00:00\n\n"
            "成功样例:\n"
            "  demo 任务完成后应写入 1923 条 TRD-001 结果、1923 条血缘记录；demo_h1 任务会写入 4 条小时级派生结果和 39 条结果到结果血缘。"
        ),
    )
    parser.add_argument("--task", default="demo", help="可用任务：demo/demo_h1/run/verify/backfill")
    parser.add_argument("--list-tasks", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--doctor", action="store_true", help="环境自检，不写任何结果")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--db-path", default=str(DEFAULT_DB))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--source-file", default=str(DEFAULT_SOURCE_FILE))
    parser.add_argument("--from", dest="from_ts", help="ISO 时间下界，例如 2024-12-09T11:40:00")
    parser.add_argument("--to", dest="to_ts", help="ISO 时间上界，例如 2024-12-11T17:00:00")
    parser.add_argument("--batch-id", help="verify 任务可指定目标批次；默认取最新结果批")
    return parser.parse_args(argv)


def _print_error(code: str, message: str, fix: str) -> None:
    print(f"[ERROR] {code}: {message}", file=sys.stderr)
    print(f"        fix: {fix}", file=sys.stderr)
