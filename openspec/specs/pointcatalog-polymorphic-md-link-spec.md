# Spec: pointcatalog-polymorphic-md-link

**日期**：2026-04-19
**对应提案**：`pointcatalog-polymorphic-md-link-proposal.md`（APPROVED & IMPLEMENTED）
**阶段映射**：stages [00, 12]

---

## Given / When / Then

### S1：Phase-1 设备级挂载（正常路径）

- **Given** 已执行 `00_init_mdm.py --reset` 与 `10_load_master_org.py` / `11_load_master_equipment.py`
- **When** 执行 `12_validate_master_data.py`
- **Then** "测点多态主数据关联"检查项 PASS，全部 7 条测点按 `md_entity_type` 命中对应主数据表，且设备级测点的 `md_equipment.entity_type == std_point_catalog.md_entity_type`

### S2：CHECK 约束拦截未知 entity_type

- **Given** schema 已应用
- **When** 尝试 `INSERT ... md_entity_type='XYZ' ...`
- **Then** DuckDB 抛出 CHECK 违反异常，插入失败

### S3：md_code 指向不存在目标（应用层拦截）

- **Given** 种子中一条 `md_entity_type='TR'`、`md_code='TR99999999'`（`md_equipment` 无此码）
- **When** 执行 `12_validate_master_data.py`
- **Then** 报告记录 `MISS_EQUIP`，overall_status=`FAIL`，进程非零退出

### S4：entity_type 与目标表 entity_type 不一致

- **Given** 一条 `md_entity_type='BV'`、`md_code='TR00030010001'`（md_equipment 中为 `TR`）
- **When** 执行校验
- **Then** 报告记录 `TYPE_MISMATCH:TR`，overall_status=`FAIL`

### S5：NOT NULL 约束拦截空值

- **Given** schema 已应用
- **When** 尝试 `INSERT` 时 `md_entity_type` 或 `md_code` 为 NULL
- **Then** DuckDB NOT NULL 约束违反，插入失败

---

## 数据契约

| 列 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `md_entity_type` | VARCHAR | NOT NULL, CHECK IN (18 码值) | 与 `dict_code.ENTITY_TYPE` 保持一致 |
| `md_code` | VARCHAR | NOT NULL | 目标主数据表业务 key |

## 路由表

| entity_type | 目标表 |
|---|---|
| `U` | `md_unit` |
| `S` | `md_station` |
| `P` | `md_site_phase` |
| `BV/FD/TR/SV/WT/BT/IV/DC/AC/DU/LV/AS/MT/ES/FR` | `md_equipment`（`entity_type` 二次校验） |
