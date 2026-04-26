"""
pipeline/00_init_mdm.py
作用：初始化数据库 Schema + 主数据（MDM）
执行：python pipeline/00_init_mdm.py [--reset]
  --reset  删除现有库后重建（谨慎使用，会清除所有数据）
"""
import duckdb
import sqlparse
import argparse
import os
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH      = PROJECT_ROOT / "data" / "db" / "local.duckdb"
SCHEMA_SQL   = PROJECT_ROOT / "schema" / "init_db.sql"


def strip_leading_comments(sql: str) -> str:
    """去掉 sqlparse 合并进来的前置注释行，保留第一条真实 SQL 语句。"""
    lines = sql.split("\n")
    result = []
    in_sql = False
    for line in lines:
        stripped = line.strip()
        if not in_sql and (stripped.startswith("--") or stripped == ""):
            continue
        in_sql = True
        result.append(line)
    return "\n".join(result).strip()


def run(reset: bool = False):
    # --reset：删除旧库
    if reset:
        if os.path.exists(DB_PATH):
            os.remove(DB_PATH)
            print(f"[RESET] 已删除旧库：{DB_PATH}")

    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = duckdb.connect(DB_PATH)

    # 读取并执行 init_db.sql
    with open(SCHEMA_SQL, encoding="utf-8") as f:
        raw = f.read()

    stmts = sqlparse.split(raw)
    errors = []
    executed = 0

    for i, stmt in enumerate(stmts):
        s = strip_leading_comments(stmt)
        if not s:
            continue
        try:
            conn.execute(s)
            executed += 1
        except Exception as e:
            errors.append((i, s[:80], str(e)))

    if errors:
        print(f"[ERROR] {len(errors)} 条语句执行失败：")
        for i, s, e in errors:
            print(f"  [{i:02d}] {s!r}")
            print(f"         -> {e}")
        conn.close()
        sys.exit(1)

    # 写 log_batch（total_points = 已初始化主数据行数，不是 SQL 语句数）
    run_id   = f"RUN-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    batch_id = f"{run_id}-MDM"
    mdm_rows = conn.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM md_unit)
          + (SELECT COUNT(*) FROM md_station)
          + (SELECT COUNT(*) FROM md_site_phase)
          + (SELECT COUNT(*) FROM std_point_catalog)
        """
    ).fetchone()[0]
    conn.execute(
        """
        INSERT OR REPLACE INTO log_batch (
            batch_id, run_id, batch_type, source_file, data_source,
            station_codes, indicator_codes, started_at, finished_at, status,
            total_points, ok_count, err_count, note
        ) VALUES (?, ?, 'MDM', NULL, NULL, ?, ?, NOW(), NOW(), 'SUCCESS', ?, ?, 0, ?)
        """,
        [
            batch_id,
            run_id,
            "SPICJSCZ003,SPICJSCZ012,SPICJSCZ037",
            "JS-DG-TRD-001,JS-DG-TRD-002",
            mdm_rows,
            mdm_rows,
            "初始化 Schema + 主数据（单位/场站/分期/标准测点）",
        ],
    )

    # 摘要输出
    tables = conn.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema='main' ORDER BY table_name"
    ).fetchall()

    dict_summary = conn.execute(
        "SELECT dict_type, COUNT(*) FROM dict_code GROUP BY dict_type ORDER BY dict_type"
    ).fetchall()

    units = conn.execute(
        "SELECT md_code, unit_full_name FROM md_unit ORDER BY md_code"
    ).fetchall()

    stations = conn.execute(
        "SELECT station_code, station_name, md_code, station_type FROM md_station ORDER BY station_code"
    ).fetchall()

    phases = conn.execute(
        "SELECT md_code, station_code, phase_name FROM md_site_phase ORDER BY md_code"
    ).fetchall()

    points = conn.execute(
        "SELECT point_id, station_code, indicator_code, is_verified "
        "FROM std_point_catalog ORDER BY indicator_code, station_code"
    ).fetchall()

    print(f"\n{'='*60}")
    print(f"  00_init_mdm.py 执行完成")
    print(f"  batch_id : {batch_id}")
    print(f"  语句数   : {executed}")
    print(f"{'='*60}")

    print(f"\n已创建表 ({len(tables)} 张)：")
    for (t,) in tables:
        print(f"  {t}")

    print(f"\n码值字典 ({sum(c for _,c in dict_summary)} 条)：")
    for dtype, cnt in dict_summary:
        print(f"  {dtype:<25} {cnt} 条")

    print(f"\n三级单位 ({len(units)} 个)：")
    for md_code, name in units:
        print(f"  {md_code}  {name}")

    print(f"\n试点场站 ({len(stations)} 个)：")
    for code, name, md_code, stype in stations:
        print(f"  {code}  {name}  [{md_code}] ({stype})")

    print(f"\n分期分区 ({len(phases)} 条)：")
    for md_code, station_code, phase_name in phases:
        print(f"  {md_code}  {station_code}  {phase_name}")

    print(f"\n标准测点 ({len(points)} 条)：")
    for pid, scode, icode, verified in points:
        v = "✓已核实" if verified else "○待核实"
        print(f"  {pid}  {scode}  {icode}  {v}")

    print()
    conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true",
                        help="删除现有库后重建（会清除所有数据）")
    args = parser.parse_args()
    run(reset=args.reset)
