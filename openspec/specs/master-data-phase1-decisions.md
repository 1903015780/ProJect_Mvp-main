# 主数据完善阶段1：架构决策记录

**日期**：2026-04-16  
**评审来源**：gstack /plan-eng-review — 主数据完善工作计划.md  
**适用任务**：Task #1–#7

---

## 决策汇总

### D-A1：md_station 主键策略

**决策**：`station_code VARCHAR` 保持为 PK；新增 `md_id BIGINT`（普通列，非 PK）和 `md_code VARCHAR`（普通列）。

**理由**：
- `station_code`（SPICJSCZ012 等）是现有数据链路（ts_raw_value、std_point_catalog）的核心 FK，Phase-1 期间全量改键成本过高。
- `md_id`/`md_code` 作为普通列用于未来与 Sheet-2 数据对账，不强制成为 PK。
- Task #5 实施时，相关字段通过 `init_db.sql` 修改 `md_station` 的 CREATE TABLE 语句，用 `--reset` 重建，不用 ALTER TABLE。

**影响文件**：`schema/init_db.sql`、`docs/1主数据初始化/主数据完善工作计划.md` Task #5 说明

---

### D-A2：新表时间戳字段

**决策**：所有新业务实体表（md_unit、md_site_phase）及辅助表（code_sequence、fault_recorder_relation）均同时加入：
```sql
created_at  TIMESTAMP DEFAULT NOW(),
updated_at  TIMESTAMP DEFAULT NOW()
```
`md_staging` 补齐 `updated_at`（已有 `created_at`）。

**理由**：编码规则第 3 节与 CLAUDE.md 均要求 `created_at`；编码规则还明确要求 `updated_at`；两者同时加成本为零，后续变更审计必需。

**影响文件**：`schema/init_db.sql` Task #3/#4/#7 对应 DDL

---

### D-A3：md_id 生成策略（已修订）

**原方案**：所有业务实体表 `md_id` 使用 DuckDB 原生自增主键。

**实际落地**：`md_id BIGINT PRIMARY KEY`，值由工作簿提供（如 202604160001）。

**修订理由**：
- 主数据工作簿已为每条记录分配了确定性 md_id，使用 IDENTITY 自增会导致库内 ID 与工作簿不一致，破坏可对账性。
- `ON CONFLICT (md_code) DO UPDATE SET md_id = EXCLUDED.md_id` 需要显式传入 md_id，与 `GENERATED ALWAYS` 语义冲突。
- 在 md_unit/md_station/md_site_phase/md_equipment 上统一为显式 BIGINT PK，保持一致性。

**影响文件**：`schema/init_db.sql` — md_unit、md_site_phase、md_equipment 的 CREATE TABLE

---

### D-A4：md_equipment.phase_no 外键迁移

**决策**：Phase-1 期间 `phase_no` 保留字典码（P1/P2/P3）。Task #4 完成创建 md_site_phase 表后，必须产出 **P1/P2/P3 → md_site_phase.md_code 对照表**，作为 Task #9（设备层导入脚本）的前置输入，在导入时完成映射写入。

**Task #4 补充输出项**：`data/output/phase_no_mapping.csv`（或写入 md_staging 待治理）

**理由**：直接改 phase_no 需要 md_site_phase 已有数据，且映射关系尚未文档化，Phase-1 分步做比一次迁移风险低。

**影响文件**：`docs/1主数据初始化/主数据完善工作计划.md` Task #4 输出部分

---

### D-C1：Task #5 实施方式

**决策**：Task #5 的 md_station 字段新增通过修改 `schema/init_db.sql` 中的 CREATE TABLE 语句实现，应用方式为 `python pipeline/00_init_mdm.py --reset`，禁止使用 ALTER TABLE 直接修改 DuckDB 文件。

同步修正：Task #5 字段清单中 `md_id BIGINT` 描述改为"普通列（非 PK，见 D-A1）"。

**理由**：CLAUDE.md 明令禁止直接修改 DuckDB；Phase-1 所有数据来自脚本，--reset 可完整重放。

---

### D-C2：辅助表字段补齐（已修订）

**决策**：
- `code_sequence` 增加 `batch_id VARCHAR NOT NULL`、`created_at`、`updated_at`（CLAUDE.md 要求每张新表均需 batch_id 和 created_at）
- `fault_recorder_relation.relation_id` 使用 `VARCHAR PRIMARY KEY`，格式 `FRR-{recorder_md_code}-{seq:03d}`，由导入脚本生成确定性 ID
- 原方案的 IDENTITY PK 在 D-A3 修订后不再适用（同理由：需要确定性、可重导的主键）

---

### D-P1：唯一约束与辅助索引

**决策**：md_unit 和 md_site_phase 在 CREATE TABLE 内联 `UNIQUE(md_code)` 约束，并在建表语句后跟随：
```sql
CREATE INDEX IF NOT EXISTS ix_md_unit_entity_type ON md_unit(entity_type);
CREATE INDEX IF NOT EXISTS ix_md_site_phase_site_code ON md_site_phase(site_code);
```

**理由**：编码规则第 7.1 节强制要求 `UNIQUE(md_code)`；缺少约束会导致重复导入无数据库层防掤。Phase-1 数据量小但约束必须在位。

---

### D-A6：std_point_catalog 测点多态主数据关联（2026-04-19 新增）

**决策**：在 `std_point_catalog` 上删除原 `equip_id`/`equip_type` 两列（7 条种子全 NULL、pipeline 无引用），新增：
```sql
md_entity_type VARCHAR NOT NULL CHECK (md_entity_type IN (18 种 ENTITY_TYPE 码值)),
md_code        VARCHAR NOT NULL
```
由 `md_entity_type` 路由到 `md_unit` (`U`) / `md_station` (`S`) / `md_site_phase` (`P`) / `md_equipment` (其余 15 种设备类型) 之一，实现 4 级任一层的多态挂载。

**理由**：
- 原 `equip_id`/`equip_type` 语义含糊（未声明是 PK 还是业务 md_code），且只覆盖设备一级，无法表达"某测点挂在三级单位/场站/分期"。
- DuckDB 不支持多态 FK，改用 CHECK(schema) + JOIN(应用层) 双层防线；应用层规则落在 `pipeline/12_validate_master_data.py`"测点多态主数据关联"校验项。
- Phase-1 无生产数据，`--reset` 即可重建，不需要过渡期。

**7 条种子回填**（全部挂到具体设备）：
| point_id | entity_type | md_code | equip_name |
|---|---|---|---|
| PT-SPICJSCZ003-001 (CUR_022) | TR | TR00030010001 | #1主变 |
| PT-SPICJSCZ003-002 | BV | BV00030010001 | 升压站 |
| PT-SPICJSCZ003-003 | BV | BV00030010001 | 升压站 |
| PT-SPICJSCZ012-001 (CUR_037) | FD | FD0001001010001 | 翔蓬26S4线 |
| PT-SPICJSCZ012-002 | BV | BV00010010001 | 升压站 |
| PT-SPICJSCZ037-001 (CUR_053) | BV | BV00020010001 | 升压站 |
| PT-SPICJSCZ037-002 | BV | BV00020010001 | 升压站 |

**影响文件**：`schema/init_db.sql`、`pipeline/12_validate_master_data.py`、`openspec/specs/pointcatalog-polymorphic-md-link-proposal.md`、`docs/数据建模设计.md`

---

## 测试变更

**文件**：`tests/test_init_mdm.py` + `tests/test_master_data_pipeline.py`

| 变更 | 说明 |
|------|------|
| `test_reset_creates_9_tables` → `test_reset_creates_base_tables` | 改为 `expected_base <= tables` 子集断言，覆盖全部 14 张表 |
| 原 5 个 stub 测试已全部激活 | md_unit UNIQUE、md_unit 时间戳、md_site_phase 存在、辅助表存在、code_sequence batch_id |
| 新增 `test_master_data_pipeline.py` | 4 个集成测试：组织层字典标准化、设备层入库+关联拆分、校验报告、改名稳定性 |

当前状态：**16 passed**（12 schema + 4 pipeline）。

---

## 全部任务已完成

Task #1–#11 已全部实施并通过测试。详见 `docs/1主数据初始化/主数据完善工作计划.md` 六、执行追踪。
