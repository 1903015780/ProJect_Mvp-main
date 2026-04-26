# AGENTS.md — 数据底座项目

面向在本仓库中工作的 AI 编码代理（OpenAI Codex 及兼容工具）的说明。

## 项目背景

这是一个用于 SPIC 江苏能源数据的本地数据校验流水线。

- **语言：** Python 3.10+（开发环境实测 3.10.12）
- **依赖：** DuckDB 1.5.x · sqlparse 0.5.x · Pandas 2.3.x · openpyxl 3.1.x · pytest 9.0.x（锁定见 `requirements.txt`，安装：`pip install -r requirements.txt`）
- **数据库：** `data/db/local.duckdb` 中的 DuckDB
- **Schema 来源：** `schema/init_db.sql` — 使用 `python pipeline/00_init_mdm.py --reset` 重新生成数据库
- **第一阶段范围：** 3 个场站（SPICJSCZ003/012/037）× 1 个指标（JS-DG-TRD-001）
- **当前最快成功路径：** `python pipeline/00_init_mdm.py --reset` + `python pipeline/20_indicator_batch.py --task demo`

## 如何构建和测试

本项目没有构建步骤。这是一个 Python 脚本项目。

**初始化数据库：**
```bash
python pipeline/00_init_mdm.py --reset
```
预期输出：创建 19 张表、158 个字典值、3 个三级单位、3 个场站、3 条分期、7 个标准测点。

**运行主数据导入链路：**
```bash
python pipeline/10_load_master_org.py       # Sheet 1-3 → md_unit/md_station/md_site_phase
python pipeline/11_load_master_equipment.py  # Sheet 4-18 → md_equipment + fault_recorder_relation
python pipeline/12_validate_master_data.py   # 完整性校验 → data/output/mdm_validation_report.md
```

**运行测点质量扫描：**
```bash
python pipeline/13_validate_point_quality.py --task master_data_health
python pipeline/13_validate_point_quality.py --task trd001_acceptance
```

**运行 TRD-001 指标样例闭环：**
```bash
python pipeline/20_indicator_batch.py --doctor
python pipeline/20_indicator_batch.py --task demo
python pipeline/20_indicator_batch.py --task verify
```

**运行指定业务阶段：**
```bash
python pipeline/01_load_historical.py
```

说明：
- `pipeline/20_indicator_batch.py` 是当前 repo 里 TRD-001 样例的实际批处理入口。
- `pipeline/02_load_timeseries.py`、`pipeline/03_quality_check.py`、`pipeline/04_compute.py`、`pipeline/05_validate.py` 仍属于 `docs/一阶段实施步骤.md` 中的规划阶段名，当前文件尚未在 repo 落地。

**修改后校验数据：**
```bash
python -c "
import duckdb
conn = duckdb.connect('data/db/local.duckdb')
print(conn.execute('SELECT COUNT(*) FROM md_station').fetchone())
print(conn.execute('SELECT COUNT(*) FROM ts_raw_value').fetchone())
"
```

## Schema 变更

- 所有 DDL 变更都必须写入 `schema/init_db.sql`。不要直接对 DuckDB 文件执行 `ALTER TABLE`。
- 修改 `init_db.sql` 后，务必运行 `python pipeline/00_init_mdm.py --reset`，验证 schema 能从零开始干净地应用成功。
- 每一张新表都必须包含 `batch_id VARCHAR NOT NULL` 和 `created_at TIMESTAMP DEFAULT NOW()`。

## 代码约定

- **当前已落地的执行入口：** `00_init_mdm.py`、`01_load_historical.py`、`10_load_master_org.py`、`11_load_master_equipment.py`、`12_validate_master_data.py`、`13_validate_point_quality.py`、`20_indicator_batch.py`。`02/03/04/05` 仍是规划中的阶段脚本名。
- **主数据导入链路（`10_*.py`/`11_*.py`/`12_*.py`）共享 `master_data_support.py` 辅助模块。**
- **测点质检与指标批处理使用包目录。** `pipeline/point_quality/` 承载规则化质检框架，`pipeline/indicator_batch/` 承载 TRD-001 批处理。
- **只能使用参数化 SQL。** 所有数据值都必须使用 `cursor.execute(sql, [params])`。
  绝不能在 SQL 中对用户输入或数据派生值使用 f-string 或 `.format()`。
- **单位 = MW。** 历史数据以 kW 到达，写入 `ts_raw_value` 前必须除以 1000。
- **可追溯性。** 插入到 `ts_raw_value` 或 `ts_quality_result` 的每一行都必须带有非空 `point_id`
  （指向 `std_point_catalog` 的外键）和 `batch_id`
  （格式：`RUN-YYYYMMDD-HHMMSS-STEP`）。
- **先记日志，再写数据。** 在某个流水线阶段插入任何数据行之前，先向 `log_batch` 写入记录。

## 不要做什么

- 测试 schema 变更时不要跳过 `--reset`。增量式变更是例外，不是常规做法。
- 不要在流水线逻辑中硬编码场站名称或测点编码。始终通过 `md_station` 或 `std_point_catalog` 关联。
- 如果 `docs/一阶段实施步骤.md` 中对应的阻塞问题（Q1/Q2/G-01/G-02）尚未解决，不要编写 01–05 阶段的流水线脚本。应先写 spec，并留下 TODO。
- 不要提交 DuckDB 文件（`data/db/local.duckdb`）。它已经在 `.gitignore` 中。

## 目录结构

```
ProJect_Mvp/
├── schema/init_db.sql       # DDL + 种子数据 — 修改这里，不要直接改数据库文件
├── pipeline/
│   ├── 00_init_mdm.py       # Schema 初始化（已完成）
│   ├── 01_load_historical.py
│   ├── master_data_support.py         # 主数据导入辅助模块
│   ├── 10_load_master_org.py          # 组织层主数据导入（Sheet 1-3）
│   ├── 11_load_master_equipment.py    # 设备层主数据导入（Sheet 4-18）
│   ├── 12_validate_master_data.py     # 主数据完整性校验
│   ├── 13_validate_point_quality.py   # 测点质量扫描入口
│   ├── 20_indicator_batch.py          # TRD-001 指标批处理入口
│   ├── point_quality/                 # 规则化测点质检框架
│   └── indicator_batch/               # 指标批处理实现
├── data/
│   ├── db/local.duckdb      # 生成文件 — 不要提交
│   ├── raw/                 # 源文件 — 只读
│   └── output/              # 计算结果与报告
├── docs/                    # 领域文档与规划
├── openspec/                # 规格、提案、变更日志
├── CLAUDE.md                # Claude Code 工作流规则
└── AGENTS.md                # 本文件
```

## 领域术语

| 术语 | 含义 |
|------|------|
| `station_code` | SPIC 一体化编码，例如 `SPICJSCZ012` |
| `point_id` | 标准测点标识，例如 `PT-SPICJSCZ003-001` |
| `batch_id` | 流水线运行标识，例如 `RUN-20260416-090000-HIST` |
| `TRD-001` | JS-DG-TRD-001 — 交易有功功率指标 |
| `quality_flag` | NULL（未检查）/ PASS / WARN / ERROR |
| `--reset` | 基于 `init_db.sql` 删除并重建 DuckDB |
