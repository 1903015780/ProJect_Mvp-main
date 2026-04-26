"""excel_header_bridge — xlsx 除 id_column 外的列头，是否都能在 std_point_catalog 找到对应测点。

C01：匹配即可
C03：增加 require_mapping_status_not 参数，命中的测点 mapping_status 不能落在黑名单
"""
from __future__ import annotations

from ..context import RuleContext, RuleResult, Severity
from . import register
from ._xlsx import load_sheet


@register("excel_header_bridge")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    path = ctx.repo_root / rule["source_file"]
    sheet = rule.get("sheet", 0)
    id_col = rule["id_column"]
    match_against = rule["value_columns_match_against"]   # [indicator_code, point_name_raw]
    reject_statuses = rule.get("require_mapping_status_not") or []

    header, _ = load_sheet(path, sheet)
    value_cols = [c for c in header if c and c != id_col]

    # 拉出 catalog 中 match_against 字段的全量映射：{value: (point_id, mapping_status)}
    match_cols = ",".join(match_against)
    rows = ctx.conn.execute(
        f"SELECT point_id, mapping_status, {match_cols} FROM std_point_catalog"
    ).fetchall()
    catalog: dict[str, tuple[str, str]] = {}
    for r in rows:
        pid, status = r[0], r[1]
        for v in r[2:]:
            if v:
                catalog.setdefault(str(v).strip().lower(), (pid, status))

    hits: list[dict] = []
    for col in value_cols:
        key = col.strip().lower()
        found = catalog.get(key)
        if not found:
            hits.append({"column": col, "reason": "no catalog match"})
            continue
        pid, status = found
        if reject_statuses and status in reject_statuses:
            hits.append({"column": col, "point_id": pid,
                         "mapping_status": status,
                         "reason": f"mapping_status in {reject_statuses}"})

    sev = Severity(rule["severity"])
    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=sev if hits else Severity.PASS,
        row_count=len(hits), sample_rows=hits[:20],
    )
