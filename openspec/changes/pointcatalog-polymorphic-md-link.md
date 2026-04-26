# Change: pointcatalog-polymorphic-md-link

**日期**：2026-04-19
**对应提案/规格**：`pointcatalog-polymorphic-md-link-proposal.md` / `-spec.md`
**状态**：IMPLEMENTED

---

## 实施内容

### 1. Schema 变更（`schema/init_db.sql`）
- `std_point_catalog` 删除 `equip_id VARCHAR` / `equip_type VARCHAR`
- 新增 `md_entity_type VARCHAR NOT NULL CHECK (... 18 码值)` + `md_code VARCHAR NOT NULL`
- 7 条种子 `INSERT` 回填：
  - `PT-SPICJSCZ003-001` → `TR` / `TR00030010001` (#1主变)
  - `PT-SPICJSCZ003-002` / `-003` → `BV` / `BV00030010001` (升压站)
  - `PT-SPICJSCZ012-001` → `FD` / `FD0001001010001` (翔蓬26S4线)
  - `PT-SPICJSCZ012-002` → `BV` / `BV00010010001` (升压站)
  - `PT-SPICJSCZ037-001` / `-002` → `BV` / `BV00020010001` (升压站)
- 头注第 4 条注释更新

### 2. 校验规则（`pipeline/12_validate_master_data.py`）
- 新增检查项 `测点多态主数据关联`：按 `md_entity_type` 路由 JOIN U/S/P/equipment，命中 + 设备类型一致才 PASS
- 失败枚举：`MISS_UNIT` / `MISS_STATION` / `MISS_PHASE` / `MISS_EQUIP` / `TYPE_MISMATCH:<actual>`

### 3. 文档同步
- `docs/数据建模设计.md` 5.7 升级条目 + 第 6 节 ER 图
- `docs/一阶段实施步骤.md` 第 109 行完成标准补充
- `openspec/specs/master-data-phase1-decisions.md` 新增 D-A6
- `CLAUDE.md` 可追溯性段新增段落

## 验证结果

- `python3 pipeline/00_init_mdm.py --reset` PASS（schema 无错）
- `python3 pipeline/10_load_master_org.py` → 3U+3S+3P
- `python3 pipeline/11_load_master_equipment.py` → 527 设备
- `python3 pipeline/12_validate_master_data.py` → "测点多态主数据关联: PASS - 全部 7 条测点按 md_entity_type 路由命中对应主数据表"
- 手工 JOIN 复查：7/7 命中、0 mismatch

## 未覆盖 / 后续

- `POINT_TYPE` dict_code 缺 `YM`，4 条 TRD-002 脉冲点 `point_type='YC'` 不精确（独立任务）
- 楼王"出线柜"目前挂升压站 BV；如后续 md_equipment 细化到出线间隔层级可升级
