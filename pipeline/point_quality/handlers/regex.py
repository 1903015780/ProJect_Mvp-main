"""regex — 列值要匹配 pattern；reject_pattern（可选）命中则也判失败。"""
from __future__ import annotations

from ..context import RuleContext, RuleResult, Severity
from . import register


@register("regex")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    table, col = rule["target"], rule["column"]
    pat = rule["pattern"]
    reject = rule.get("reject_pattern")
    where = [f"{col} IS NOT NULL", f"{col} <> ''"]
    params: list = []
    failing = [f"NOT regexp_matches({col}, ?)"]
    params.append(pat)
    if reject:
        failing.append(f"regexp_matches({col}, ?)")
        params.append(reject)
    where.append("(" + " OR ".join(failing) + ")")
    sql = f"SELECT {col} FROM {table} WHERE " + " AND ".join(where)
    rows = ctx.conn.execute(sql, params).fetchall()
    sev = Severity(rule["severity"])
    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=sev if rows else Severity.PASS,
        row_count=len(rows),
        sample_rows=[{col: r[0]} for r in rows[:20]],
    )
