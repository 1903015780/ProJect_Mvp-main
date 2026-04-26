"""timestamp_gaps — key_column 按时间排序后相邻点差 ≠ expected_freq_minutes 即命中。"""
from __future__ import annotations

from datetime import datetime, timedelta

from ..context import RuleContext, RuleResult, Severity
from . import register
from ._xlsx import load_sheet

FMTS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y/%m/%d %H:%M:%S")


def _parse(s: str) -> datetime | None:
    s = s.strip()
    for fmt in FMTS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


@register("timestamp_gaps")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    path = ctx.repo_root / rule["source_file"]
    sheet = rule.get("sheet", 0)
    key = rule["key_column"]
    expected = timedelta(minutes=rule["expected_freq_minutes"])
    _, rows = load_sheet(path, sheet)

    ts = sorted({t for r in rows if (t := _parse(str(r.get(key) or ""))) is not None})
    hits: list[dict] = []
    for a, b in zip(ts, ts[1:]):
        delta = b - a
        if delta != expected:
            hits.append({"from": a.isoformat(), "to": b.isoformat(),
                         "delta": str(delta), "expected": str(expected)})
    sev = Severity(rule["severity"])
    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=sev if hits else Severity.PASS,
        row_count=len(hits), sample_rows=hits[:20],
    )
