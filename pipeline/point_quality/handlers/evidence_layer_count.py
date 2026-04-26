"""evidence_layer_count — 每个 point_id 的证据层数 ≥ min_layers；特殊 point 额外行数要求。

rule:
  min_layers: 4
  special:
    - match: "CUR_053"
      in: [point_name_raw, indicator_code]
      min_rows: 5
"""
from __future__ import annotations

from ..context import RuleContext, RuleResult, Severity
from . import register


@register("evidence_layer_count")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    min_layers = rule["min_layers"]

    hits: list[dict] = []
    # 每个 point 的证据层数
    rows = ctx.conn.execute("""
        SELECT c.point_id, COUNT(DISTINCT e.layer) AS layers, COUNT(*) AS rows
        FROM std_point_catalog c
        LEFT JOIN std_point_evidence e ON e.point_id = c.point_id
        GROUP BY c.point_id
    """).fetchall()
    per_point = {r[0]: {"layers": r[1], "rows": r[2]} for r in rows}

    for pid, info in per_point.items():
        if info["layers"] < min_layers:
            hits.append({"point_id": pid, "layers": info["layers"],
                         "required": min_layers, "reason": "layers_lt_min"})

    # special：匹配的 point 要额外满足 min_rows
    for sp in rule.get("special", []) or []:
        needle = sp["match"]
        fields = sp["in"]
        min_rows = sp["min_rows"]
        where = " OR ".join(f"{f} LIKE ?" for f in fields)
        params = [f"%{needle}%"] * len(fields)
        matched = ctx.conn.execute(
            f"SELECT point_id FROM std_point_catalog WHERE {where}", params
        ).fetchall()
        for (pid,) in matched:
            info = per_point.get(pid, {"rows": 0})
            if info["rows"] < min_rows:
                hits.append({"point_id": pid, "rows": info["rows"],
                             "required_rows": min_rows,
                             "reason": f"special:{needle} rows_lt_min"})

    sev = Severity(rule["severity"])
    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=sev if hits else Severity.PASS,
        row_count=len(hits), sample_rows=hits[:20],
    )
