# CLAUDE.md — 数据底座项目

## 项目概览

这是一个用于 SPIC 江苏能源数据的本地数据校验流水线。第一阶段目标：
针对 3 个场站 × 1 个指标（JS-DG-TRD-001），先把可复跑的本地验证样板跑通。

当前 repo 已落地的最短闭环是：
主数据导入 → 历史样例入库 → 测点质量扫描 → TRD-001 指标批处理样例 → 验收报告。

`pipeline/02_load_timeseries.py`、`pipeline/03_quality_check.py`、`pipeline/04_compute.py`、`pipeline/05_validate.py` 仍属于路线图中的阶段拆分，当前不要在文档里写成已存在入口。

**技术栈：** Python 3.10+ · DuckDB 1.5.x · sqlparse 0.5.x · Pandas 2.3.x · openpyxl 3.1.x  
**依赖锁定：** `requirements.txt`（`~=X.Y.Z` 仅允许补丁更新，保证 schema 与质检结果可复现）  
**数据库：** `data/db/local.duckdb`（单文件，由 `--reset` 重建）  
**Schema 唯一事实来源：** `schema/init_db.sql`

## Schema 规则

- **不要直接修改 DuckDB** 来做 schema 变更。所有 DDL 都必须写在 `schema/init_db.sql` 中。
- 应用 schema 变更：`python pipeline/00_init_mdm.py --reset`
- `--reset` 会删除并重建整个数据库。第一阶段可以安全执行（没有生产数据）。
- 每一张新表都需要：主键、`batch_id VARCHAR NOT NULL`、`created_at TIMESTAMP DEFAULT NOW()`。
- 指向 `md_station.station_code` 的外键必须使用 SPIC 一体化编码（SPICJSCZ003/012/037），不要使用平台编码（30000232 等）。

## 流水线执行

按当前 repo 的真实入口执行。不要把规划中的脚本当成已落地命令。

```bash
# schema 与主数据链路
python pipeline/00_init_mdm.py --reset   # schema + 种子数据（19 表 + 158 码值）
python pipeline/10_load_master_org.py          # Sheet 1-3 → md_unit/md_station/md_site_phase
python pipeline/11_load_master_equipment.py    # Sheet 4-18 → md_equipment + fault_recorder_relation
python pipeline/12_validate_master_data.py     # 完整性校验 → data/output/mdm_validation_report.md

# 历史样例与测点质量
python pipeline/01_load_historical.py          # 历史 Excel → ts_raw_value
python pipeline/13_validate_point_quality.py --task trd001_acceptance

# TRD-001 指标样例闭环
python pipeline/20_indicator_batch.py --doctor
python pipeline/20_indicator_batch.py --task demo
python pipeline/20_indicator_batch.py --task verify
```

说明：
- `13_validate_point_quality.py` 当前负责测点身份、桥接和样例时序扫描报告。
- `20_indicator_batch.py` 当前负责 TRD-001 的注册、样例原始值装载、计算和验收。
- `02/03/04/05` 仍是 `一阶段实施步骤.md` 里的规划阶段名，不是当前文件。

## 可追溯性要求

写入 `ts_raw_value` 或 `ts_quality_result` 的每一行都必须具备：
- `point_id` — 指向 `std_point_catalog` 的有效外键
- `batch_id` — 格式为 `RUN-YYYYMMDD-HHMMSS-{STEP}`（例如 `RUN-20260416-090000-HIST`）

每次流水线运行都必须在写入任何数据行之前先写入一条 `log_batch` 记录。

**std_point_catalog 测点 → 主数据挂载**（2026-04-19 升级）：每条测点必须声明 `md_entity_type` + `md_code`（均 NOT NULL）。`md_entity_type` 路由：`U`→`md_unit`、`S`→`md_station`、`P`→`md_site_phase`、其余 15 种设备码值→`md_equipment`（且 `md_equipment.entity_type` 必须与声明一致）。校验规则在 `pipeline/12_validate_master_data.py`"测点多态主数据关联"，失败非零退出。

## 数据规则

- **单位：** 写入 `ts_raw_value.raw_value` 前，所有数值都必须统一标准化为 **MW**。
  历史数据是 kW，需要除以 1000。
- **时间戳：** 统一存储为 UTC，或者在使用本地时间时明确写明文档说明。必须保持一致。
- **场站识别：** 测点通过 `std_point_catalog.station_code` 映射到场站。
  不要硬编码场站名称，始终通过目录表关联。
- **当前指标批处理入口：** TRD-001 样例通过 `20_indicator_batch.py` 落 `ts_indicator_result` / `ts_indicator_lineage`。
- **质量门禁现状：** `13_validate_point_quality.py` 当前以报告为主；把 `ts_raw_value` 行级检查写回 `ts_quality_result` 仍在 `openspec/specs/stage3-point-quality-extension-proposal.md` 里，未落地前不得宣称已经启用强门禁。
- **SCADA 接口 ID 类型纪律：** `std_point_catalog.rt_point_id`、厂站 ID 数值版、
  SPIC 编号等 18 位整数 ID **必须**全程当字符串处理。pandas/openpyxl 显式 `dtype=str`，
  禁止 numeric 中转。原因：18 位整数超出 IEEE 754 双精度安全范围（2^53 ≈ 9×10¹⁵），
  float 路径会四舍五入。历史教训见 `docs/试点阶段数据建模设计.md` 的 rt_point_id 修订说明。
- **测点身份字段：** `std_point_catalog.point_name_raw` 是 SPIC 桥接表里的"指标名称"
  （业务别名），不是物理信号名；物理信号名/装置名/RDF/点号/间隔分别落在 `signal_name /
  device_name / rdf_id / local_point_no / bay_name`。证据轨迹（≥4 层，CUR_053 多 1 行楼王匹配核对）落 `std_point_evidence`。

## 阻塞问题

在编写 01–05 流水线脚本之前，先确认以下问题：

| ID | 问题 | 状态 |
|----|------|------|
| Q1 | 时序数据格式（CSV/JSON？列名？频率？） | 待确认 |
| Q2 | 历史 Excel 的列名、时间范围、行结构 | 已确认（见 `docs/一阶段实施步骤.md`） |
| G-01 | 3 个场站的主数据采集表是否齐全 | 部分完成 |
| G-02 | TRD-001 的 6 个一次/二次测点映射是否已核实 | 部分完成 |

对于尚未解决的阻塞问题，不要直接实现流水线脚本，应先写 spec 并保留 TODO。

## OpenSpec 工作流

实现非平凡变更前，使用 `openspec/` 目录进行规划。

1. **提案（Proposal）** — 如果变更涉及 schema、增加流水线阶段或修改质量规则，先创建
   `openspec/specs/{change-name}-proposal.md`。
2. **规格（Spec）** — 提案获批后，创建 `openspec/specs/{change-name}-spec.md`，使用
   Given/When/Then 格式。命名规则参考 `openspec/config.yaml`。
3. **任务（Tasks）** — 将 spec 拆成任务。每个任务 ≤ 2 小时，并映射到一个阶段或一个 schema 变更。
4. **变更日志（Change log）** — 实现完成后，在 `openspec/changes/{change-name}.md` 中记录变更。

以下情况可以跳过提案步骤：`dict_code` 新增、小型 SQL 修复、文档更新。

## 代码风格

- Python 文件：每个流水线阶段一个脚本。当前不做共享库，第一阶段允许复制粘贴。
- Python 中的 SQL：只有在标识符（表名/列名）场景下才可使用 f-string。所有值都必须使用参数化查询
  （`cursor.execute(sql, [val1, val2])`）。
- 将进度信息输出到 stdout，包含阶段名和行数统计。用户需要看到当前进展。
- 发生错误时：打印出问题数据行、错误信息，并以非零状态码退出。

## 技能路由

当任务匹配到技能时，优先调用对应技能：

- Schema 变更、主数据规划、流水线设计 → `/gstack-office-hours`
- 流水线脚本中的 bug、异常行数、数据不一致 → `/gstack-investigate`
- 提交流水线脚本前做代码审查 → `/gstack-review`
- 某个阶段完成并确认可用后 → `/gstack-checkpoint`

## Design System

所有视觉和 UI 决策都必须先读 `DESIGN.md`。

本仓库的设计系统唯一事实来源是：

- `DESIGN.md`
- `https://ant.design/docs/spec/introduce-cn/`
- `docs/5前端设计/Ant Design System/README.md`
- `docs/5前端设计/Ant Design System/colors_and_type.css`
- `docs/5前端设计/Ant Design System/preview/`

实现页面时不要偏离 Ant Design / Ant Design Pro 的企业应用语言，除非用户明确批准。

在 QA、设计审查或页面实现时，如果代码风格与 `DESIGN.md` 不一致，应优先把实现拉回设计系统，而不是继续叠加局部样式。
