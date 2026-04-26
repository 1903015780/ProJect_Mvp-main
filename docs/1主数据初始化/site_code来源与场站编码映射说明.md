# site_code 来源与场站编码映射说明

## 结论

- `md_station.station_code` 继续作为库内主键，保持与 `std_point_catalog / ts_raw_value` 的既有外键链路兼容。
- `md_station.md_code` 与 `md_station.site_code` 统一取自 `楼王海翔大有主数据.xlsx` Sheet-2 `场站编码` 列。
- 当前 Phase A 三个场站中，`md_code == site_code`，后续若平台编码和业务编码分离，再单独扩展。

## 来源字段

- 工作簿：`docs/1主数据初始化/主数据-楼王海翔大有主数据.xlsx`
- Sheet：`2-新能源场站基础信息`
- 来源列：`场站编码`

## 最小映射表

| station_code | Sheet-2 场站名称 | site_code / md_code |
|---|---|---|
| `SPICJSCZ012` | 海翔如海风电 | `30000232` |
| `SPICJSCZ037` | 楼王光伏 | `40000798` |
| `SPICJSCZ003` | 中电大有风电 | `30000241` |

## 展示名对账说明

| 系统展示名 | 工作簿场站名称 | 说明 |
|---|---|---|
| 海翔如东H7 | 海翔如海风电 | 同一场站，保留系统内展示名，同时新增 `station_name_master` 保存工作簿名 |
| 大有风电 | 中电大有风电 | 同一场站，处理方式同上 |
| 楼王光伏 | 楼王光伏 | 无差异 |

## 落地结果

- `schema/init_db.sql` 已补齐 `md_station.md_code/site_code/station_name_master`
- `pipeline/10_load_master_org.py` 已按该映射导入
- `data/output/phase_no_mapping.csv` 已以该场站映射为基础生成
