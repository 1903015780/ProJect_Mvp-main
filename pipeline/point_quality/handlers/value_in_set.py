"""value_in_set — 列值必须在枚举集合 values 中（NULL/空串放行）。"""
from __future__ import annotations

from ..context import RuleContext, RuleResult, Severity
from . import register


@register("value_in_set")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    table, col = rule["target"], rule["column"]
    values = rule["values"]
    placeholders = ", ".join(["?"] * len(values))
    sql = (
        f"SELECT {col} FROM {table} "
        f"WHERE {col} IS NOT NULL AND {col} <> '' "
        f"AND {col} NOT IN ({placeholders})"
    )
    rows = ctx.conn.execute(sql, values).fetchall()
    sev = Severity(rule["severity"])
    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=sev if rows else Severity.PASS,
        row_count=len(rows),
        sample_rows=[{col: r[0]} for r in rows[:20]],
    )
