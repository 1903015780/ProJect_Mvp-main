"""xlsx 读入辅助：返回 [header_cols, list[dict] rows]，值保持字符串（rt_point_id 纪律）。"""
from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook


def load_sheet(
    path: Path, sheet: str | int = 0
) -> tuple[list[str], list[dict[str, str | None]]]:
    wb = load_workbook(filename=str(path), read_only=True, data_only=True)
    ws = wb[sheet] if isinstance(sheet, str) else wb.worksheets[sheet]
    rows_iter = ws.iter_rows(values_only=True)
    header = [str(c) if c is not None else "" for c in next(rows_iter)]
    n = len(header)
    out: list[dict[str, str | None]] = []
    for row in rows_iter:
        if all(v is None or v == "" for v in row):
            continue
        out.append({header[i]: (None if v is None else str(v)) for i, v in enumerate(row[:n])})
    wb.close()
    return header, out
