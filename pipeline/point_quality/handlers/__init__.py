"""Handler 注册表。

使用：
    from pipeline.point_quality.handlers import register, HANDLERS

    @register("not_null")
    def handle_not_null(ctx: RuleContext) -> RuleResult: ...

13 个 handler 逐个建文件后在此导入（或 `importlib.import_module` 自动扫描）。
"""
from __future__ import annotations

from typing import Callable

from ..context import RuleContext, RuleResult

HandlerFn = Callable[[RuleContext], RuleResult]

HANDLERS: dict[str, HandlerFn] = {}


def register(check_type: str) -> Callable[[HandlerFn], HandlerFn]:
    def _wrap(fn: HandlerFn) -> HandlerFn:
        if check_type in HANDLERS:
            raise ValueError(f"重复注册 handler: {check_type}")
        HANDLERS[check_type] = fn
        return fn
    return _wrap


def get(check_type: str) -> HandlerFn:
    if check_type not in HANDLERS:
        raise KeyError(
            f"未注册 handler: {check_type}。已注册: {sorted(HANDLERS)}"
        )
    return HANDLERS[check_type]


# 13 个 handler 全部注册
from . import (  # noqa: E402,F401
    not_null, regex, value_in_dict, value_in_set,
    sql, uniqueness_family, polymorphic_fk, evidence_layer_count,
    excel_header_bridge, range_from_catalog,
    delta_threshold, duplicate_key, timestamp_gaps,
)
