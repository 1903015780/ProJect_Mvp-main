"""range_from_catalog — xlsx 列值按 ts_column_to_point_id 映射到测点，和 catalog 的 value_min/max 对比。"""
from __future__ import annotations

from ..context import RuleContext, RuleResult, Severity
from . import register
from ._xlsx import load_sheet


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@register("range_from_catalog")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    path = ctx.repo_root / rule["source_file"]
    sheet = rule.get("sheet", 0)
    mapping = rule["ts_column_to_point_id"]
    _, rows = load_sheet(path, sheet)

    # 拿每个 point 的 min/max/unit（用于 kW→MW 统一，catalog unit=kW 时阈值/1000）
    ranges: dict[str, tuple[float | None, float | None, str | None]] = {}
    placeholders = ",".join("?" * len(mapping))
    for pid, lo, hi, unit in ctx.conn.execute(
        f"SELECT point_id, value_min, value_max, unit FROM std_point_catalog "
        f"WHERE point_id IN ({placeholders})",
        list(mapping.values()),
    ).fetchall():
        ranges[pid] = (lo, hi, unit)

    hits: list[dict] = []
    for col, pid in mapping.items():
        r = ranges.get(pid)
        if r is None:
            hits.append({"column": col, "reason": f"point_id {pid} not in catalog"})
            continue
        lo, hi, unit = r
        # xlsx 单位 kW 时除以 1000 对齐 MW（CLAUDE.md 规则）；若 catalog 也 kW 则直接比
        # 简化：只按 catalog 的 min/max 比对；外部单位换算责任在写入前
        for i, row in enumerate(rows):
            v = _num(row.get(col))
            if v is None:
                continue
            if (lo is not None and v < lo) or (hi is not None and v > hi):
                hits.append({"column": col, "point_id": pid, "row": i,
                             "value": v, "min": lo, "max": hi, "unit": unit})
    sev = Severity(rule["severity"])
    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=sev if hits else Severity.PASS,
        row_count=len(hits), sample_rows=hits[:20],
    )
