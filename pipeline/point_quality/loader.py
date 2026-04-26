"""YAML 加载 + task 解析。

关键行为：
1. 加载 rules / tasks，校验规则 id 唯一、task.rules 引用存在。
2. `resolve_task(name)`：extends 递归展开 → rules 合并去重（保持首次出现顺序） → overrides 覆盖 severity。
3. overrides 只改合并后规则副本，不动原始 rules 定义。
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml


class TaskError(Exception):
    """用法错误：未知 task / 未知 rule id / YAML 结构错误。主脚本应非零退出。"""


def load_config(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    _validate_config(cfg)
    return cfg


def _validate_config(cfg: dict[str, Any]) -> None:
    rules = cfg.get("rules") or []
    tasks = cfg.get("tasks") or {}
    task_types = cfg.get("task_types") or {}

    ids = [r["id"] for r in rules]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        raise TaskError(f"重复的规则 id: {sorted(dup)}")

    known = set(ids)
    for tname, tdef in tasks.items():
        for rid in tdef.get("rules", []) or []:
            if rid not in known:
                raise TaskError(f"task '{tname}' 引用未知规则 id: {rid}")
        for rid in (tdef.get("overrides") or {}):
            if rid not in known:
                raise TaskError(f"task '{tname}' overrides 未知规则 id: {rid}")
        for parent in tdef.get("extends", []) or []:
            if parent not in tasks:
                raise TaskError(f"task '{tname}' extends 未知 task: {parent}")
        task_type = tdef.get("task_type")
        if task_type and task_type not in task_types:
            raise TaskError(f"task '{tname}' 引用未知 task_type: {task_type}")


def get_task_definition(cfg: dict[str, Any], name: str) -> dict[str, Any]:
    tasks = cfg.get("tasks", {})
    if name not in tasks:
        raise TaskError(
            f"未知 task: {name}。可用: {sorted(tasks.keys())}"
        )
    task = deepcopy(tasks[name])
    task.setdefault("name", name)
    task_type_key = task.get("task_type")
    if task_type_key:
        task_type = deepcopy((cfg.get("task_types") or {}).get(task_type_key, {}))
        task["task_type_meta"] = task_type
        task.setdefault("enabled_for_execution", task_type.get("enabled_for_execution", True))
    else:
        task["task_type_meta"] = {}
        task.setdefault("enabled_for_execution", True)
    task.setdefault("display_name", name)
    task.setdefault("description", "")
    task.setdefault("decision_summary", "")
    task.setdefault("report_mode", "batch_or_legacy")
    return task


def task_is_executable(cfg: dict[str, Any], name: str) -> bool:
    return bool(get_task_definition(cfg, name).get("enabled_for_execution", True))


def list_tasks(
    cfg: dict[str, Any], *, include_disabled: bool = False
) -> list[tuple[str, str, int, int]]:
    """返回 [(name, description, rule_count, override_count), ...]。"""
    out = []
    for name in cfg.get("tasks", {}):
        task = get_task_definition(cfg, name)
        if not include_disabled and not task.get("enabled_for_execution", True):
            continue
        resolved, overrides = _resolve_inner(cfg, name, seen=set())
        desc = task.get("description", "")
        out.append((name, desc, len(resolved), len(overrides)))
    return out


def resolve_task(
    cfg: dict[str, Any], name: str, *, require_executable: bool = True
) -> list[dict[str, Any]]:
    """返回按合并顺序、已应用 overrides 的规则副本列表。"""
    task = get_task_definition(cfg, name)
    if require_executable and not task.get("enabled_for_execution", True):
        raise TaskError(f"task '{name}' 为展示实例，当前不支持执行")
    merged_ids, override_map = _resolve_inner(cfg, name, seen=set())
    rules_by_id = {r["id"]: r for r in cfg["rules"]}
    out = []
    for rid in merged_ids:
        rule = dict(rules_by_id[rid])   # 副本，避免污染原始
        if rid in override_map:
            rule.update(override_map[rid])
        out.append(rule)
    return out


def _resolve_inner(
    cfg: dict[str, Any], name: str, seen: set[str]
) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """递归展开 extends：先父后自；rules 去重保持首次出现顺序；overrides 合并（本层覆盖父层）。"""
    if name in seen:
        raise TaskError(f"task 循环引用: {name}")
    seen.add(name)
    tdef = cfg["tasks"][name]

    merged_ids: list[str] = []
    overrides: dict[str, dict[str, Any]] = {}

    for parent in tdef.get("extends", []) or []:
        pids, povr = _resolve_inner(cfg, parent, seen.copy())
        for rid in pids:
            if rid not in merged_ids:
                merged_ids.append(rid)
        overrides.update(povr)

    for rid in tdef.get("rules", []) or []:
        if rid not in merged_ids:
            merged_ids.append(rid)

    for rid, patch in (tdef.get("overrides") or {}).items():
        overrides[rid] = {**overrides.get(rid, {}), **patch}

    return merged_ids, overrides
