"""sql — 直接跑 rule.sql；返回 ≥1 行即命中，行内容作为样例。"""
from __future__ import annotations

from ..context import RuleContext, RuleResult, Severity
from . import register


@register("sql")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    cur = ctx.conn.execute(rule["sql"])
    cols = [d[0] for d in cur.description] if cur.description else []
    rows = cur.fetchall()
    sev = Severity(rule["severity"])
    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=sev if rows else Severity.PASS,
        row_count=len(rows),
        sample_rows=[dict(zip(cols, r)) for r in rows[:20]],
    )
