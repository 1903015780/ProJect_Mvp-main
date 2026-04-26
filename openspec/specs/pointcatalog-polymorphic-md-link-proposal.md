# Proposal: pointcatalog-polymorphic-md-link

**日期**：2026-04-19
**提案来源**：第一阶段 CUR 证据链审查后续 — 测点目录缺少指向主数据明细的关联字段
**状态**：APPROVED & IMPLEMENTED（2026-04-19 用户确认"挂载到设备上"，schema 已落地）

---

## 背景与问题

当前 `std_point_catalog` 只通过 `station_code` 连到 `md_station`（场站级），
而 `equip_id` / `equip_type` 两列虽然存在，但 7 条种子全部为 NULL，且：

1. 字段语义含糊 —— 未声明指向 `md_equipment.equip_id`（PK）还是 `md_code`（业务 key），
   与 CLAUDE.md"主数据外键使用 SPIC 一体化编码（md_code）"的纪律不一致。
2. 仅覆盖"设备级"一种关联粒度，无法表达"某测点挂在某分期"（例如楼王光伏 1 期整体）
   或"某测点是三级单位级"（例如跨场站汇总点）。
3. 没有 FK、也没有校验规则，任何脏值都可以写入。

业务上需要让每条测点至少显式挂到一个主数据对象（三级单位 / 场站 / 分期分区 / 设备明细四级中的一级）。

## 提案范围

在 `std_point_catalog` 上用**多态主数据关联字段对**（`md_entity_type` + `md_code`）
替换现有的 `equip_id` / `equip_type`，并在 `pipeline/12_validate_master_data.py`
中增加一条对应的完整性校验规则。

受影响阶段：`stages: [00, 12]`
是否有 schema 变更：**yes**（见下方 SQL diff）
是否需要 `--reset`：**yes**（删除 2 列 + 新增 2 列 + 回填 7 条种子）
阻塞依赖状态：
- G-01（主数据采集表齐全）：**已足够支撑设备级挂载** —— md_equipment 已含各场站 TR/BV/FD 层设备；CUR_022→#1主变(TR)、CUR_037→翔蓬26S4线(FD)、CUR_053→升压站(BV,出线柜归属升压站出线间隔)，TRD-002 4 条关口/脉冲点挂本站升压站(BV)。
- G-02（6 个测点映射已核实）：**本提案为 G-02 提供必要字段**，不构成阻塞。
- Q1 / Q2：不相关。

## 设计

### 字段定义

```sql
md_entity_type VARCHAR NOT NULL,  -- 多态目标层类型；受 dict_code.ENTITY_TYPE 约束
md_code        VARCHAR NOT NULL,  -- 目标主数据表的业务 key（md_code 列）
```

`md_entity_type` 允许取值与目标表对应关系：

| entity_type | 目标表 | 说明 |
|---|---|---|
| `'U'` | `md_unit` | 三级单位级测点 |
| `'S'` | `md_station` | 场站级测点（Phase-1 默认） |
| `'P'` | `md_site_phase` | 分期分区级测点 |
| `'BV' / 'FD' / 'TR' / 'SV' / 'WT' / 'BT' / 'IV' / 'DC' / 'AC' / 'DU' / 'LV' / 'AS' / 'MT' / 'ES' / 'FR'` | `md_equipment` | 设备明细级测点（依 entity_type 二次定位设备种类） |

### 为什么不建硬 FK

DuckDB 不支持多态 FK（一个列不能同时引用多张表）。用 `CHECK + 应用层 JOIN 校验`
的双层防线替代：

- **Schema 层 CHECK**：限定 `md_entity_type` 只能是上表 18 个码值之一；
- **应用层校验**（`pipeline/12_validate_master_data.py` 新规则）：按 `md_entity_type`
  路由到对应主数据表，JOIN 校验 `md_code` 存在；失败记入 `mdm_validation_report.md`。

### 旧字段处理

`equip_id` / `equip_type` **直接删除**。已确认（Grep 验证）整个 `pipeline/` 下
没有任何代码引用 `std_point_catalog.equip_id` 或 `.equip_type`（11/12 号脚本
里出现的 `equip_id` / `equip_type` 都是 `md_equipment` 表的列）。
Phase-1 无生产数据、`--reset` 安全，无需 deprecate 过渡期。

### Schema SQL diff（正向）

```sql
-- 替换 std_point_catalog 中的两列
-- OLD:
--   equip_id        VARCHAR,
--   equip_type      VARCHAR,
-- NEW:
    md_entity_type VARCHAR NOT NULL
                   CHECK (md_entity_type IN (
                     'U','S','P',
                     'BV','FD','TR','SV','WT','BT','IV','DC','AC',
                     'DU','LV','AS','MT','ES','FR'
                   )),
    md_code        VARCHAR NOT NULL,
```

同步修改 schema/init_db.sql 中 7 条 `std_point_catalog` 种子 `INSERT`，按装置/间隔挂到具体设备（md_equipment）：

| point_id | hist_field | 装置来源 | md_entity_type | md_code | md_equipment.equip_name |
|---|---|---|---|---|---|
| PT-SPICJSCZ003-001 | cur_022 | #1主变220千伏测控 | `TR` | `TR00030010001` | #1主变 |
| PT-SPICJSCZ003-002 | cur_087 | 46F2关口表(归升压站) | `BV` | `BV00030010001` | 升压站 |
| PT-SPICJSCZ003-003 | cur_041 | 陈家港关口(跨站引用,本站挂升压站) | `BV` | `BV00030010001` | 升压站 |
| PT-SPICJSCZ012-001 | cur_037 | 220kV翔蓬26S4线 | `FD` | `FD0001001010001` | 翔蓬26S4线 |
| PT-SPICJSCZ012-002 | cur_089 | 关口(归升压站) | `BV` | `BV00010010001` | 升压站 |
| PT-SPICJSCZ037-001 | cur_053 | 出线柜(归升压站出线间隔) | `BV` | `BV00020010001` | 升压站 |
| PT-SPICJSCZ037-002 | cur_087 | 脉冲关口(归升压站) | `BV` | `BV00020010001` | 升压站 |

### Schema SQL diff（回滚）

```sql
-- 回滚：复原 equip_id / equip_type 两列（NULL）
-- ALTER TABLE std_point_catalog DROP COLUMN md_entity_type;
-- ALTER TABLE std_point_catalog DROP COLUMN md_code;
-- ALTER TABLE std_point_catalog ADD COLUMN equip_id VARCHAR;
-- ALTER TABLE std_point_catalog ADD COLUMN equip_type VARCHAR;
-- 实际操作仍通过修改 schema/init_db.sql + --reset，禁止裸 ALTER。
```

### 对现有种子数据行的影响

- 14 张表中仅 `std_point_catalog` 受影响；7 条种子 `INSERT` 语句全部修改。
- `std_point_evidence`、`ts_raw_value`、`ts_quality_result` 等下游表不受影响
  —— 它们只引用 `point_id`，不涉及 `equip_id`。
- `dict_code.ENTITY_TYPE` 18 条码值已存在（schema:124-141），无需增加。

## Scenarios（Given/When/Then）

### Scenario 1：Phase-1 默认场站级挂靠（正常路径）

- **Given** 已执行 `00_init_mdm.py --reset`，`md_station` 中含 SPICJSCZ003
- **When** 插入 `PT-SPICJSCZ003-001` 种子，`md_entity_type='S'`、`md_code='30000241'`
- **Then** `std_point_catalog` 中该行存在，且 `12_validate_master_data.py` 在
  `md_station` 中以 `md_code='30000241'` 精确命中 1 行，校验通过

### Scenario 2：未来升级到设备级（G-01 完成后）

- **Given** `md_equipment` 中已导入 `#1主变220千伏测控`，`md_code='30000241-BV-001'`，`entity_type='BV'`
- **When** 将 `PT-SPICJSCZ003-001` 的 `md_entity_type` 改为 `'BV'`、`md_code='30000241-BV-001'`
- **Then** 校验规则按 `'BV'` 路由到 `md_equipment` JOIN，命中通过；且结果表中
  `md_equipment.entity_type` 必须等于 `'BV'`（二次校验防错配）

### Scenario 3：未知 entity_type 被拦截（CHECK 触发）

- **Given** schema 已应用
- **When** 尝试 `INSERT ... md_entity_type='XYZ'`
- **Then** DuckDB 抛出 CHECK 违反异常，插入失败；进程以非零退出码结束并打印问题行

### Scenario 4：md_code 指向不存在目标（应用层拦截）

- **Given** `md_entity_type='S'`、`md_code='99999999'`（`md_station` 中不存在）
- **When** 执行 `12_validate_master_data.py`
- **Then** 校验规则在 `mdm_validation_report.md` 中记录一条 ERROR：
  `point_id=..., md_entity_type='S', md_code='99999999', reason='md_station 中无此 md_code'`
  进程以非零退出码结束

### Scenario 5：entity_type 与目标表 entity_type 不一致

- **Given** `md_entity_type='BV'`（期望升压站），`md_code` 在 `md_equipment` 中
  存在但 `entity_type='WT'`（风机）
- **When** 执行校验
- **Then** 报告记录 ERROR：`实际实体类型=WT，声明=BV`，进程非零退出

## 数据血缘

- source：`schema/init_db.sql`（种子 `std_point_catalog` INSERT）
- transform：无（纯主数据关联字段，不做单位换算）
- target：`std_point_catalog.md_entity_type`、`std_point_catalog.md_code`
- 下游消费：`pipeline/12_validate_master_data.py` 新校验规则、
  未来 `04_compute.py` 可通过该字段按实体层级做聚合

## 任务拆解预览（通过后落到 tasks）

| # | 任务 | 阶段 | 预计工时 |
|---|---|---|---|
| T1 | 修改 `schema/init_db.sql`：删 `equip_id`/`equip_type`，加 `md_entity_type`/`md_code`（带 CHECK），回填 7 条种子 | 00 | 0.5h |
| T2 | 在 `pipeline/12_validate_master_data.py` 增加多态校验规则 + 报告段落 | 12 | 1.5h |
| T3 | 执行 `python pipeline/00_init_mdm.py --reset` 验证 schema；执行 `12_validate_master_data.py` 验证校验规则 | — | 0.5h |
| T4 | 更新 memory `project_pointcatalog_review.md`，标注多态关联落地、G-02 前置条件已备齐 | — | 0.2h |

## 评审问题

1. `md_entity_type` 的 CHECK 码值要不要做成从 `dict_code.ENTITY_TYPE` 动态生成？
   DuckDB 不支持 CHECK 引用其他表，需在 schema 变更时手动同步；目前 18 种且稳定，
   建议硬编码 + 注释"与 dict_code.ENTITY_TYPE 保持一致"。
2. `pipeline/10_load_master_org.py` / `11_load_master_equipment.py` 目前不会更新
   `std_point_catalog`，本次变更后是否需要在 `11_*` 末尾加一段"可选：同步测点
   → 设备级关联升级"？我的倾向：**不加**，保持脚本职责单一，升级由专门的
   `13_upgrade_pointcatalog_md_link.py`（未来任务）承担。
