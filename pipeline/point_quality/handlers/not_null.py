"""not_null — columns 中任一为 NULL 或空串即命中。

两种模式：
- 默认（catalog 校验，如 A01）：只产出 sample_rows 给报告用，不写库。
- `persist_to_db: true` 且 `target: ts_raw_value`：额外填充 persist_rows，
  由 persist.write_results 写入 ts_quality_result。其他 target 组合暂不支持。
"""
from __future__ import annotations

from ..context import RuleContext, RuleResult, Severity
from . import register


def _null_predicate(conn, table: str, cols: list[str]) -> str:
    """按列的 DuckDB 类型构造 null/空 判定：数值类型只查 IS NULL，字符类型含空串。"""
    type_map = dict(conn.execute(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_name = ?", [table],
    ).fetchall())
    preds = []
    for c in cols:
        dtype = (type_map.get(c) or "").upper()
        is_numeric = any(k in dtype for k in ("INT", "DECIMAL", "DOUBLE", "FLOAT", "REAL", "NUMERIC"))
        if is_numeric or "TIMESTAMP" in dtype or "DATE" in dtype or "BOOLEAN" in dtype:
            preds.append(f"{c} IS NULL")
        else:
            preds.append(f"({c} IS NULL OR {c} = '')")
    return " OR ".join(preds)


@register("not_null")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    table = rule["target"]
    cols = rule["columns"]
    persist = bool(rule.get("persist_to_db", False))

    where = _null_predicate(ctx.conn, table, cols)
    severity = Severity(rule["severity"])

    if persist:
        if table != "ts_raw_value":
            raise ValueError(
                f"not_null handler: persist_to_db 当前仅支持 target=ts_raw_value，"
                f"收到 target={table}（rule_id={rule['id']}）"
            )
        # ts_raw_value 自带 station_code / indicator_code / point_id / ts / value
        select_cols = ["station_code", "indicator_code", "point_id", "ts", "value"]
        for c in cols:
            if c not in select_cols:
                select_cols.append(c)
        sql = f"SELECT {', '.join(select_cols)} FROM {table} WHERE {where}"
        rows = ctx.conn.execute(sql).fetchall()
        status = severity if rows else Severity.PASS
        persist_rows = []
        for r in rows:
            row = dict(zip(select_cols, r))
            hit_cols = [c for c in cols if row.get(c) is None or row.get(c) == ""]
            persist_rows.append({
                "station_code": row["station_code"],
                "indicator_code": row["indicator_code"],
                "point_id": row["point_id"],
                "ts": row["ts"],
                "raw_value": row.get("value"),
                "check_result": status.value,
                "check_detail": f"null_or_empty columns={hit_cols}",
            })
        return RuleResult(
            rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
            severity=severity, status=status, row_count=len(rows),
            sample_rows=[dict(zip(select_cols, r)) for r in rows[:20]],
            persist_rows=persist_rows,
        )

    # 既有路径：catalog 等非持久化校验
    sql = f"SELECT {', '.join(cols)} FROM {table} WHERE {where}"
    rows = ctx.conn.execute(sql).fetchall()
    return RuleResult(
        rule_id=rule["id"],
        rule_name=rule["name"],
        layer=rule["layer"],
        severity=severity,
        status=severity if rows else Severity.PASS,
        row_count=len(rows),
        sample_rows=[dict(zip(cols, r)) for r in rows[:20]],
    )
