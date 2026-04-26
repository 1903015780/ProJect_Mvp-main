"""测点质量检核测试支持。

- `pipeline_path` 把 pipeline/ 挂上 sys.path
- `fresh_db` 返回已 apply init_db.sql、已清空 std_point_* 的 in-memory DuckDB
- `load_fixture` / `insert_fixture_rows` / `run_rule` 串起 fixture→handler→RuleResult
"""
from __future__ import annotations

import sys
from pathlib import Path

import copy
import tempfile

import duckdb
import pytest
import yaml
from openpyxl import Workbook

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_SQL = REPO_ROOT / "schema" / "init_db.sql"
FIXTURES = REPO_ROOT / "tests" / "fixtures"

sys.path.insert(0, str(REPO_ROOT / "pipeline"))


@pytest.fixture
def fresh_db():
    """In-memory DuckDB：schema + 字典/主数据种子，但 std_point_* 清空。"""
    conn = duckdb.connect(":memory:")
    conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
    # 清掉规则目标表的种子；dict_code / md_* 保留，rules 可能要用
    conn.execute("DELETE FROM std_point_evidence")
    conn.execute("DELETE FROM std_point_catalog")
    yield conn
    conn.close()


def load_fixture(rule_id: str) -> dict:
    path = FIXTURES / f"{rule_id}.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def insert_rows(conn: duckdb.DuckDBPyConnection, table: str, rows: list[dict]) -> None:
    if not rows:
        return
    cols = list(rows[0].keys())
    placeholders = ", ".join(["?"] * len(cols))
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})"
    for r in rows:
        conn.execute(sql, [r.get(c) for c in cols])


def run_rule(conn, rule: dict, repo_root: Path = REPO_ROOT):
    """调 handler，返回 RuleResult。"""
    from point_quality import handlers as _h  # noqa: F401 触发注册
    from point_quality.context import RuleContext
    from point_quality.handlers import get

    ctx = RuleContext(rule=rule, conn=conn, repo_root=repo_root, batch_id="RUN-TEST")
    return get(rule["check"])(ctx)


def apply_fixture_section(
    conn, rule: dict, section: dict, tmp_dir: Path
) -> tuple[dict, Path]:
    """处理 fixture 的 positive / negative section：
    - 把普通 key 当作表名插入 DB 行
    - `_xlsx` key 写成临时 xlsx，并返回一份 rule 副本，source_file 指向 tmp 路径、
      repo_root 替换为 tmp_dir（handler 用 repo_root / source_file 解析）
    """
    patched = copy.deepcopy(rule)
    repo_root = REPO_ROOT
    for table, payload in (section or {}).items():
        if table == "_xlsx":
            xlsx_path = tmp_dir / "fixture.xlsx"
            wb = Workbook()
            # 删除默认 sheet
            default = wb.active
            wb.remove(default)
            for sheet_name, sheet_def in payload.items():
                ws = wb.create_sheet(sheet_name)
                header = sheet_def["header"]
                ws.append(header)
                for row in sheet_def.get("rows", []):
                    ws.append(row)
            wb.save(xlsx_path)
            patched["source_file"] = xlsx_path.name
            repo_root = tmp_dir
        else:
            insert_rows(conn, table, payload)
    return patched, repo_root


@pytest.fixture
def xlsx_tmp(tmp_path):
    """提供 tmp_path 供 xlsx fixtures 写文件。"""
    return tmp_path
