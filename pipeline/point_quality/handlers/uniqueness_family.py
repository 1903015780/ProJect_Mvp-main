"""uniqueness_family — 多列唯一性组合体检。

rules[]:
  - {column: X, mode: strict}      # 列严格唯一（含 NULL 也算一组）
  - {column: X, mode: not_null}    # 非 NULL 部分唯一（NULL 放行）
"""
from __future__ import annotations

from ..context import RuleContext, RuleResult, Severity
from . import register


@register("uniqueness_family")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    table = rule["target"]
    hits: list[dict] = []
    for sub in rule["rules"]:
        col = sub["column"]
        mode = sub.get("mode", "strict")
        where = "" if mode == "strict" else f"WHERE {col} IS NOT NULL AND {col} <> ''"
        sql = f"""
            SELECT {col}, COUNT(*) AS cnt
            FROM {table} {where}
            GROUP BY {col}
            HAVING COUNT(*) > 1
        """
        for val, cnt in ctx.conn.execute(sql).fetchall():
            hits.append({"column": col, "value": val, "count": cnt, "mode": mode})
    sev = Severity(rule["severity"])
    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=sev if hits else Severity.PASS,
        row_count=len(hits), sample_rows=hits[:20],
    )
