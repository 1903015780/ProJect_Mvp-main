"""polymorphic_fk — std_point_catalog.md_entity_type 路由到不同主数据表的 md_code。

路由：
  U → md_unit.md_code
  S → md_station.md_code
  P → md_site_phase.md_code
  其余 15 种 → md_equipment.md_code 且 md_equipment.entity_type == md_entity_type
"""
from __future__ import annotations

from ..context import RuleContext, RuleResult, Severity
from . import register

EXPLICIT = {"U": "md_unit", "S": "md_station", "P": "md_site_phase"}


@register("polymorphic_fk")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    table = rule["target"]

    # 未知 md_entity_type（既不在显式路由里，也不在 md_equipment 能识别的范围内）
    equip_types_sql = (
        "SELECT dict_code FROM dict_code WHERE dict_type = 'ENTITY_TYPE' "
        "AND dict_code NOT IN ('U','S','P')"
    )
    equip_types = {r[0] for r in ctx.conn.execute(equip_types_sql).fetchall()}

    hits: list[dict] = []
    # 显式 3 类
    for et, parent in EXPLICIT.items():
        rows = ctx.conn.execute(f"""
            SELECT p.point_id, p.md_entity_type, p.md_code
            FROM {table} p
            LEFT JOIN {parent} m ON m.md_code = p.md_code
            WHERE p.md_entity_type = ? AND m.md_code IS NULL
        """, [et]).fetchall()
        for r in rows:
            hits.append({"point_id": r[0], "md_entity_type": r[1], "md_code": r[2],
                         "expected_in": parent})

    # 未知 entity_type：既不是 U/S/P 也不在 ENTITY_TYPE 字典里
    known = set(EXPLICIT.keys()) | equip_types
    if known:
        placeholders_k = ", ".join(["?"] * len(known))
        unknown_rows = ctx.conn.execute(f"""
            SELECT point_id, md_entity_type, md_code
            FROM {table}
            WHERE md_entity_type NOT IN ({placeholders_k})
        """, list(known)).fetchall()
    else:
        unknown_rows = ctx.conn.execute(
            f"SELECT point_id, md_entity_type, md_code FROM {table}"
        ).fetchall()
    for r in unknown_rows:
        hits.append({"point_id": r[0], "md_entity_type": r[1], "md_code": r[2],
                     "expected_in": "unknown entity_type (无路由)"})

    # 设备 15 类
    if equip_types:
        placeholders = ", ".join(["?"] * len(equip_types))
        rows = ctx.conn.execute(f"""
            SELECT p.point_id, p.md_entity_type, p.md_code
            FROM {table} p
            LEFT JOIN md_equipment e
              ON e.md_code = p.md_code AND e.entity_type = p.md_entity_type
            WHERE p.md_entity_type IN ({placeholders}) AND e.md_code IS NULL
        """, list(equip_types)).fetchall()
        for r in rows:
            hits.append({"point_id": r[0], "md_entity_type": r[1], "md_code": r[2],
                         "expected_in": "md_equipment (w/ entity_type match)"})

    sev = Severity(rule["severity"])
    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=sev if hits else Severity.PASS,
        row_count=len(hits), sample_rows=hits[:20],
    )
