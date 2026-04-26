"""Markdown 报告渲染。Summary + 每条规则 Details。"""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from pathlib import Path

from .context import RuleResult, Severity


def render(
    task_name: str,
    batch_id: str,
    results: list[RuleResult],
    out_path: Path,
    *,
    task_display_name: str | None = None,
    task_type_label: str | None = None,
) -> None:
    content = render_text(
        task_name,
        batch_id,
        results,
        task_display_name=task_display_name,
        task_type_label=task_type_label,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(content, encoding="utf-8")


def render_text(
    task_name: str,
    batch_id: str,
    results: list[RuleResult],
    *,
    task_display_name: str | None = None,
    task_type_label: str | None = None,
) -> str:
    lines: list[str] = []
    lines.append("# Point Quality Report")
    lines.append(f"Generated: {datetime.utcnow().isoformat()}Z")
    lines.append(f"Task: {task_name}")
    if task_display_name:
        lines.append(f"Task Display: {task_display_name}")
    if task_type_label:
        lines.append(f"Task Type: {task_type_label}")
    lines.append(f"Batch: {batch_id}")
    lines.append("")
    lines.extend(_summary(results))
    lines.append("")
    lines.append("## Details")
    for r in results:
        lines.extend(_detail(r))
    return "\n".join(lines)


def _summary(results: list[RuleResult]) -> list[str]:
    by_layer: dict[str, dict[str, int]] = defaultdict(
        lambda: {"rules": 0, "ERROR": 0, "WARN": 0, "PASS": 0}
    )
    for r in results:
        by_layer[r.layer]["rules"] += 1
        by_layer[r.layer][r.status.value] += 1
    out = ["## Summary", "| Layer | Rules | ERROR | WARN | PASS |",
           "|-------|-------|-------|------|------|"]
    for layer in sorted(by_layer):
        s = by_layer[layer]
        out.append(f"| {layer} | {s['rules']} | {s['ERROR']} | {s['WARN']} | {s['PASS']} |")
    return out


def _detail(r: RuleResult) -> list[str]:
    header = f"### [{r.rule_id}] {r.rule_name} — {r.status.value}"
    if r.status != Severity.PASS:
        header += f" ({r.row_count} rows)"
    out = [header]
    if r.message:
        out.append(f"_{r.message}_")
    if r.sample_rows:
        cols = list(r.sample_rows[0].keys())
        out.append("| " + " | ".join(cols) + " |")
        out.append("|" + "|".join(["---"] * len(cols)) + "|")
        for row in r.sample_rows[:20]:
            out.append("| " + " | ".join(str(row.get(c, "")) for c in cols) + " |")
    out.append("")
    return out
