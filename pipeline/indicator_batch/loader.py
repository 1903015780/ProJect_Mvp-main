"""indicator task YAML 加载与解析。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

KNOWN_STEPS = {"register", "load_sample_raw", "compute", "verify"}


class TaskError(Exception):
    """indicator task 配置错误。"""

    def __init__(self, code: str, message: str, fix: str):
        super().__init__(message)
        self.code = code
        self.message = message
        self.fix = fix

    def __str__(self) -> str:
        return self.message


def load_config(path: Path) -> dict[str, Any]:
    try:
        import yaml
    except ModuleNotFoundError as exc:
        if exc.name == "yaml":
            raise TaskError(
                "IND-DEPENDENCY-MISSING",
                "缺少运行依赖 PyYAML（模块 yaml），无法读取指标 task 配置。",
                "先执行 pip install -r requirements.txt，再重新运行指标 CLI。",
            ) from exc
        raise

    try:
        with path.open("r", encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh) or {}
    except FileNotFoundError as exc:
        raise TaskError(
            "IND-CONFIG-NOTFOUND",
            f"找不到指标 task 配置文件: {path}",
            "确认 --config 路径正确，或恢复默认文件 config/indicator_tasks.yaml。",
        ) from exc
    except yaml.YAMLError as exc:
        raise TaskError(
            "IND-CONFIG-INVALID",
            f"指标 task 配置不是合法 YAML: {path}",
            "修正 YAML 语法后重试。",
        ) from exc
    except OSError as exc:
        raise TaskError(
            "IND-CONFIG-READ-FAILED",
            f"读取指标 task 配置失败: {path} ({exc})",
            "检查配置文件权限，或重新生成 config/indicator_tasks.yaml。",
        ) from exc

    if not isinstance(cfg, dict):
        raise TaskError(
            "IND-CONFIG-INVALID",
            f"指标 task 配置根节点必须是对象: {path}",
            "将 YAML 顶层改为包含 tasks 的字典结构。",
        )
    _validate_config(cfg)
    return cfg


def _validate_config(cfg: dict[str, Any]) -> None:
    tasks = cfg.get("tasks") or {}
    if not isinstance(tasks, dict):
        raise TaskError(
            "IND-CONFIG-INVALID",
            "indicator_tasks.yaml 中的 tasks 必须是字典。",
            "将 tasks 改为 task_name -> 配置对象 的映射。",
        )
    for name, task in tasks.items():
        for parent in task.get("extends", []) or []:
            if parent not in tasks:
                raise TaskError(
                    "IND-CONFIG-INVALID",
                    f"task '{name}' extends 未知 task: {parent}",
                    "修正 extends 中的父 task 名称。",
                )
        for step in task.get("steps", []) or []:
            if step not in KNOWN_STEPS:
                raise TaskError(
                    "IND-CONFIG-INVALID",
                    f"task '{name}' 包含未知 step: {step}",
                    "仅使用 register/load_sample_raw/compute/verify 这 4 个 step。",
                )


def list_tasks(cfg: dict[str, Any]) -> list[tuple[str, str, int]]:
    out: list[tuple[str, str, int]] = []
    for name, task in cfg.get("tasks", {}).items():
        if task.get("hidden") or name.startswith("_"):
            continue
        resolved = resolve_task(cfg, name)
        out.append((name, task.get("description", ""), len(resolved["steps"])))
    return out


def resolve_task(cfg: dict[str, Any], name: str) -> dict[str, Any]:
    tasks = cfg.get("tasks", {})
    if name not in tasks:
        visible = sorted(
            task_name for task_name, task in tasks.items()
            if not task.get("hidden") and not task_name.startswith("_")
        )
        raise TaskError(
            "IND-TASK-UNKNOWN",
            f"未知 task: {name}。可用: {visible}",
            "使用 --list-tasks 查看当前可执行任务。",
        )

    resolved = _resolve_inner(tasks, name, seen=set())
    return {
        "name": name,
        "description": tasks[name].get("description", ""),
        "steps": resolved,
    }


def _resolve_inner(tasks: dict[str, Any], name: str, seen: set[str]) -> list[str]:
    if name in seen:
        raise TaskError(
            "IND-CONFIG-INVALID",
            f"task 循环引用: {name}",
            "修正 indicator_tasks.yaml 中的 extends 关系，避免循环继承。",
        )
    seen.add(name)

    merged: list[str] = []
    task = tasks[name]
    for parent in task.get("extends", []) or []:
        for step in _resolve_inner(tasks, parent, seen.copy()):
            if step not in merged:
                merged.append(step)

    for step in task.get("steps", []) or []:
        if step not in merged:
            merged.append(step)
    return merged
