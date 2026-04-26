"""delta_threshold — 按 ts_column 排序后相邻样本差超过阈值即命中。

前置：rule 必须给出 ts_column + expected_freq_minutes。
- 时序列按 ts 升序
- 仅比较相邻 ts 差约等于 expected_freq 的样本对（容差 ±10%）
- 遇到 gap（或无法解析的 ts）则重置 prev，不跨 gap 比较
- diff > abs_threshold_mw 或 rate > rate_threshold 即命中
"""
from __future__ import annotations

from datetime import datetime, timedelta

from ..context import RuleContext, RuleResult, Severity
from . import register
from ._xlsx import load_sheet

FMTS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y/%m/%d %H:%M:%S")


def _parse_ts(s: str) -> datetime | None:
    s = s.strip()
    for fmt in FMTS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _num(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@register("delta_threshold")
def handle(ctx: RuleContext) -> RuleResult:
    rule = ctx.rule
    path = ctx.repo_root / rule["source_file"]
    sheet = rule.get("sheet", 0)
    ts_col = rule["ts_column"]
    expected = timedelta(minutes=rule["expected_freq_minutes"])
    tol = expected * 0.1  # ±10% 容差
    cols = rule["columns"]
    rate_th = float(rule.get("rate_threshold", 0) or 0)
    abs_th = float(rule.get("abs_threshold_mw", 0) or 0)
    _, rows = load_sheet(path, sheet)

    enriched = []
    for r in rows:
        ts = _parse_ts(str(r.get(ts_col) or ""))
        if ts is not None:
            enriched.append((ts, r))
    enriched.sort(key=lambda x: x[0])

    hits: list[dict] = []
    for col in cols:
        prev_ts: datetime | None = None
        prev_val: float | None = None
        for ts, r in enriched:
            cur = _num(r.get(col))
            if cur is not None and prev_val is not None and prev_ts is not None:
                gap = ts - prev_ts
                if abs(gap - expected) <= tol:
                    diff = abs(cur - prev_val)
                    if prev_val != 0:
                        rate = diff / abs(prev_val)
                    else:
                        rate = 0.0 if diff == 0 else float("inf")
                    if (rate_th and rate > rate_th) or (abs_th and diff > abs_th):
                        hits.append({
                            "column": col, "from_ts": prev_ts.isoformat(),
                            "to_ts": ts.isoformat(), "prev": prev_val, "curr": cur,
                            "abs_delta": diff, "rate": rate,
                        })
                # 非相邻样本 → 继续推进 prev（下一轮用当前值做基准）
            if cur is not None:
                prev_ts, prev_val = ts, cur

    sev = Severity(rule["severity"])
    return RuleResult(
        rule_id=rule["id"], rule_name=rule["name"], layer=rule["layer"],
        severity=sev, status=sev if hits else Severity.PASS,
        row_count=len(hits), sample_rows=hits[:20],
    )
