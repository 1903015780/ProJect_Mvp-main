# md_equipment 单表策略决策

## 决策

- Phase A 采用 **单表 `md_equipment` + 关键字段升正式列**。
- 不在当前阶段按实体类型拆成 18 张物理表。

## 原因

- 当前目标是完成三场站主数据入库、对账与校验，不是做最终上线态的设备建模。
- 工作簿 15 张设备 Sheet 合计 527 行，单表足以支撑当前导入、父级链路校验、字典标准化和故障录波关系拆分。
- 若现在分表，会显著放大导入脚本、校验脚本和跨表父子关系维护成本。

## 当前正式列范围

- 通用主键与归属：`equip_id/md_id/md_code/parent_md_code/entity_type/station_code/site_code/unit_code/phase_md_code/phase_no`
- 通用识别字段：`equip_type/equip_name/equip_name_std/erp_kks_code/new_kks_code`
- 类型化字段：`line_type/trans_type/inverter_type/auto_sys_type/storage_tech/battery_type/cooling_type`
- 电气与额定参数：`voltage_level/voltage_high_kv/voltage_low_kv/rated_voltage/max_voltage/rated_current/rated_capacity/rated_power_kw`
- 风机关键字段：`latitude/longitude/altitude/hub_height_m/rotor_diameter_m/cut_in_speed/cut_out_speed`
- 其余原始字段：保留在 `meta_json`

## 父级关系分工

- `parent_md_code`：统一表达跨实体父级关系，可指向场站、分期或其他设备
- `phase_md_code`：显式保存所属分期，便于校验和聚合
- `fault_recorder_relation`：承接 Sheet-18 多值关联，不把多值文本硬塞进设备表

## 后续边界

- 若进入正式上线阶段，再评估按 `BOOSTER_SUB / FEEDER / BOX_TRANS / WIND_TURBINE / INVERTER ...` 拆表
- Phase A 不再讨论“是否单表”，只维护当前单表字段清单
