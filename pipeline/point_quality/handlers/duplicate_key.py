"""duplicate_key — 重复键检查。

两种模式：
- xlsx（既有）：source_file + sheet + key_column(单列) → Counter 去重
- 表模式（新）：target + key_column(列或列数组) + persist_to_db
  使用 ROW_NUMBER() 标记 rn>1 的行为 duplicate（规格"保留第一条"语义），
  填 persist_rows 写 ts_quality_result。
"""
from __future__ import annotations

from collections import Counter

from ..context import RuleContext, RuleResult, Severity
from . import register
from ._xlsx import load_sheet


@register("duplicate_key")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    persist = bool(rule.get("persist_to_db", False))
    target = rule.get("target")

    if target or persist:
        return _handle_table(ctx)
    return _handle_xlsx(ctx)


def _handle_xlsx(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    path = ctx.repo_root / rule["source_file"]
    sheet = rule.get("sheet", 0)
    key = rule["key_column"]
    _, rows = load_sheet(path, sheet)
    counts = Counter(r.get(key) for r in rows if r.get(key))
    dups = [{"key": k, "count": c} for k, c in counts.items() if c > 1]
    sev = Severity(rule["severity"])
    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=sev if dups else Severity.PASS,
        row_count=len(dups), sample_rows=dups[:20],
    )


def _handle_table(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    target = rule["target"]
    if target != "ts_raw_value":
        raise ValueError(
            f"duplicate_key handler: 表模式当前仅支持 target=ts_raw_value，"
            f"收到 target={target}（rule_id={rule['id']}）"
        )
    key = rule["key_column"]
    key_cols = [key] if isinstance(key, str) else list(key)
    if not key_cols:
        raise ValueError(f"duplicate_key: key_column 为空（rule_id={rule['id']}）")

    partition = ", ".join(key_cols)
    sql = f"""
        SELECT station_code, indicator_code, point_id, ts, value, rn
        FROM (
            SELECT station_code, indicator_code, point_id, ts, value,
                   ROW_NUMBER() OVER (PARTITION BY {partition} ORDER BY id) AS rn
            FROM ts_raw_value
        )
        WHERE rn > 1
    """
    rows = ctx.conn.execute(sql).fetchall()
    sev = Severity(rule["severity"])
    status = sev if rows else Severity.PASS

    persist_rows = []
    sample_rows = []
    for station, indicator, pid, ts, value, rn in rows:
        detail = f"duplicate key=({', '.join(key_cols)}) seq={rn}"
        persist_rows.append({
            "station_code": station,
            "indicator_code": indicator,
            "point_id": pid,
            "ts": ts,
            "raw_value": value,
            "check_result": status.value,
            "check_detail": detail,
        })
        if len(sample_rows) < 20:
            sample_rows.append({
                "point_id": pid, "ts": ts, "value": value, "seq": rn,
            })

    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=status, row_count=len(rows),
        sample_rows=sample_rows, persist_rows=persist_rows,
    )
