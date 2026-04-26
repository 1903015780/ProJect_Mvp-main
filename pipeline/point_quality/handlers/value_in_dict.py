"""value_in_dict — 列值必须出现在 dict_code（dict_type=<rule.dict_type>）。"""
from __future__ import annotations

from ..context import RuleContext, RuleResult, Severity
from . import register


@register("value_in_dict")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    table, col = rule["target"], rule["column"]
    dict_type = rule["dict_type"]
    sql = f"""
        SELECT {col} FROM {table}
        WHERE {col} IS NOT NULL AND {col} <> ''
          AND {col} NOT IN (SELECT dict_code FROM dict_code WHERE dict_type = ?)
    """
    rows = ctx.conn.execute(sql, [dict_type]).fetchall()
    sev = Severity(rule["severity"])
    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=sev if rows else Severity.PASS,
        row_count=len(rows),
        sample_rows=[{col: r[0]} for r in rows[:20]],
    )
