"""RuleContext / RuleResult / Severity — handler 的输入输出协议。"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

import duckdb


class Severity(str, Enum):
    ERROR = "ERROR"
    WARN = "WARN"
    PASS = "PASS"


@dataclass
class RuleContext:
    """每条规则运行时拿到的一次性上下文。"""
    rule: dict[str, Any]              # 合并 overrides 后的规则副本（含 id / name / severity / check / ...）
    conn: duckdb.DuckDBPyConnection   # DuckDB 连接（生产为文件，测试为 :memory:）
    repo_root: Path                   # 仓库根目录，xlsx 相对路径在此解析
    batch_id: str                     # RUN-YYYYMMDD-HHMMSS-PQC


@dataclass
class RuleResult:
    """handler 返回。severity 由规则定义决定，status 由 handler 判定。"""
    rule_id: str                      # 短 id，如 A01
    rule_name: str                    # 可读名，如 required_fields
    layer: str                        # A/B/C/D
    severity: Severity                # ERROR / WARN （PASS 时填原 severity 也可）
    status: Severity                  # PASS / ERROR / WARN — 实际命中结果
    row_count: int = 0                # 命中行数
    sample_rows: list[dict[str, Any]] = field(default_factory=list)   # 前 N 行样例（仅供报告）
    # 持久化行：handler 填入后由 persist.write_results 写入 ts_quality_result。
    # 必填键：station_code, indicator_code, check_result(PASS/WARN/ERROR), check_detail
    # 可选键：point_id, ts (datetime), raw_value
    persist_rows: list[dict[str, Any]] = field(default_factory=list)
    message: str = ""                 # 附加说明（如 handler 抛错时的原因）
