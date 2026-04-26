"""指标批处理 Markdown 报告。"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any


def render_batch_report(
    *,
    out_path: Path,
    task_name: str,
    batch_id: str,
    steps: list[str],
    range_from: str | None,
    range_to: str | None,
    step_results: dict[str, Any],
) -> None:
    lines = [
        "# Indicator Batch Report",
        f"Generated: {datetime.utcnow().isoformat()}Z",
        f"Task: {task_name}",
        f"Batch: {batch_id}",
        f"Steps: {', '.join(steps)}",
        f"Range: {range_from or 'MIN'} -> {range_to or 'MAX'}",
        "",
        "## Step Summary",
        "| Step | Status | Detail |",
        "|------|--------|--------|",
    ]
    for step in steps:
        detail = step_results.get(step, {})
        lines.append(
            f"| {step} | {detail.get('status', 'SKIP')} | {detail.get('detail', '')} |"
        )

    compute = step_results.get("compute")
    if compute:
        lines.extend(
            [
                "",
                "## Result Snapshot",
                f"- rows_written: {compute.get('rows_written', 0)}",
                f"- lineage_written: {compute.get('lineage_written', 0)}",
                f"- stations: {', '.join(compute.get('stations', [])) or 'N/A'}",
                f"- quality_warnings: {compute.get('quality_warn_rows', 0)}",
            ]
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")

def render_acceptance_report(
    *,
    out_path: Path,
    batch_id: str,
    acceptance: list[dict[str, Any]],
) -> None:
    lines = [
        "# Indicator Acceptance Report",
        f"Generated: {datetime.utcnow().isoformat()}Z",
        f"Target Batch: {batch_id}",
        "",
        "## Checks",
        "| Check | Status | Detail |",
        "|-------|--------|--------|",
    ]
    for item in acceptance:
        lines.append(f"| {item['name']} | {item['status']} | {item['detail']} |")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
