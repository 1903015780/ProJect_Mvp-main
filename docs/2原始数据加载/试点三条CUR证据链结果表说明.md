# 试点三条CUR证据链结果表说明

## 1. 目标

本次工作只覆盖试点范围内的 3 条交易有功功率链路：

- `CUR_022` -> 大有风电
- `CUR_037` -> 海翔如海风电
- `CUR_053` -> 楼王光伏

目标不是做全站测点治理模型，而是先把这 3 条链路各自对应到具体集控测点，并形成一份可复核、可交接、可继续用于后续链路验证的结果表。

最终交付物为：

- [试点三条CUR证据链结果表.xlsx](/mnt/c/Users/何峰/Desktop/国电投江苏数据治理/收资分析/测点表/试点三条CUR证据链结果表.xlsx:1)

该工作簿包含两个 `sheet`：

- `结果表`
- `证据表`


## 2. 使用的数据文件

本次处理的核心输入文件如下。

### 2.1 试点原始测点文件

- `收资分析/测点表/集控测点表（试点）/1.楼王光伏/lwyc.xlsx`
- `收资分析/测点表/集控测点表（试点）/1.楼王光伏/lwycb.xlsx`
- `收资分析/测点表/集控测点表（试点）/2.大有风电/dyyc.xlsx`
- `收资分析/测点表/集控测点表（试点）/2.大有风电/dyycb.xlsx`

说明：

- 楼王和大有本次直接回到试点原始测点表做精确定位。
- 海翔没有回原始四张表重跑，而是复用既有合并结果。

### 2.2 桥接与明细入口文件

- `收资分析/测点表/SPIC-JS-002交易单元&调度单元测点_试点场站筛选.xlsx`
- `收资分析/测点表/测点-交易有功功率查询结果导出.xlsx`

作用：

- `SPIC-JS-002...xlsx` 提供 `CUR -> 遥测ID/厂站ID/实时接口ID` 的桥接关系
- `测点-交易有功功率查询结果导出.xlsx` 提供 `CUR_022 / CUR_037 / CUR_053` 的业务入口和时间序列样本

### 2.3 本次复用的既有中间产物

- `收资分析/海翔如海风电/集控侧合并.xlsx`
- `收资分析/楼王/楼王光伏/楼王集控点匹配核对结果.xlsx`

说明：

- 海翔本次直接复用 `集控侧合并.xlsx`
- 楼王的 `楼王集控点匹配核对结果.xlsx` 只作为辅助核查线索使用，没有作为最终命中的唯一依据


## 3. 处理过程

### 3.1 范围收敛

先将范围固定为三站三条 `CUR`：

- 大有 -> `CUR_022`
- 海翔 -> `CUR_037`
- 楼王 -> `CUR_053`

不扩展到更多指标，不扩展到更多场站，也不建设通用平台。

### 3.2 桥接关系确认

从 `SPIC-JS-002交易单元&调度单元测点_试点场站筛选.xlsx` 中确认 3 条桥接记录，关键字段包括：

- `所属电站`
- `场站名称`
- `场站编号`
- `所属调度单元`
- `调度单元编号`
- `所属交易单元`
- `交易单元编号`
- `指标名称`
- `遥测ID`
- `厂站ID`
- `历史采样保存表名`
- `历史采样保存域名`
- `对应实时接口ID`

其中 `历史采样保存域名` 分别命中：

- `cur_022`
- `cur_037`
- `cur_053`

### 3.3 CUR 明细校核

从 `测点-交易有功功率查询结果导出.xlsx` 中读取 `sheet1`，核对：

- `CUR_022`
- `CUR_037`
- `CUR_053`

每条 `CUR` 都保留了样本起止时间和样本点数，用于写入结果表中的校核字段。

### 3.4 候选测点定位

#### 大有

按桥接表中的 `遥测ID`：

- `其他遥测量表 中电大有风电 #1主变220千伏测控_测量_线路1测量有功功率 值`

在以下文件中做精确命中：

- `dyyc.xlsx`
- `dyycb.xlsx`

结果：

- `dyyc.xlsx` 命中 1 条主候选
- `dyycb.xlsx` 命中 1 条补充标准信息
- 结论为 `已确认`

#### 海翔

按桥接表中的 `遥测ID`：

- `其他遥测量表 H7海上风电场 220kV翔蓬26S4线有功功率P 值`

在既有合并结果 `集控侧合并.xlsx` 的 `测点汇总` 中做精确命中。

结果：

- 命中 `220kV翔蓬26S4线有功功率P/值`
- 结论为 `已确认`

#### 楼王

按桥接表中的 `遥测ID`：

- `其他遥测量表 楼王光伏电站 出线柜P 值`

先核查既有中间产物 `楼王集控点匹配核对结果.xlsx`，但该文件未保留此点的等价映射，因此最终回到试点原始测点表精确命中：

- `lwyc.xlsx`
- `lwycb.xlsx`

结果：

- `lwyc.xlsx` 命中 1 条主候选
- `lwycb.xlsx` 命中 1 条补充标准信息
- 结论为 `已确认`

特别说明：

- 楼王这条最终是可靠的，但可靠性的直接来源是试点原始测点表，不是既有匹配结果文件
- 该事实已写入最终结果表 `备注` 和 `证据表`

### 3.5 判定规则

本次判定规则固定为三态：

- `已确认`
- `待确认`
- `未匹配`

规则如下：

- 主候选命中 1 条 -> `已确认`
- 主候选并列超过 1 条 -> `待确认`
- 主候选未命中 -> `未匹配`

### 3.6 输出结果

脚本最终生成一个双 `sheet` 工作簿：

- `结果表`
  记录每个 `CUR` 的业务入口、桥接字段、最终候选、判定结论
- `证据表`
  展开记录 `SPIC桥接 -> CUR明细 -> 候选测点 -> 辅助说明`


## 4. 本次使用的 Python 文件

以下按“直接执行”和“参考/复用关系核查”区分。

### 4.1 本次直接执行的脚本

#### 1. `scripts/generate_pilot_cur_point_workbook.py`

路径：

- [generate_pilot_cur_point_workbook.py](/mnt/c/Users/何峰/Desktop/国电投江苏数据治理/scripts/generate_pilot_cur_point_workbook.py:1)

作用：

- 读取桥接表、CUR 明细、试点测点文件和复用产物
- 生成 `结果表` 与 `证据表`
- 固化三态判定规则和最终输出 schema

本次实际生成命令：

```bash
python3 scripts/generate_pilot_cur_point_workbook.py
```

#### 2. `tests/test_generate_pilot_cur_point_workbook.py`

路径：

- [test_generate_pilot_cur_point_workbook.py](/mnt/c/Users/何峰/Desktop/国电投江苏数据治理/tests/test_generate_pilot_cur_point_workbook.py:1)

作用：

- 建立最小测试夹具
- 回归校验双 `sheet` schema
- 覆盖 `已确认 / 待确认 / 未匹配` 三种状态

本次实际执行命令：

```bash
python3 -m unittest discover -s tests -p 'test_generate_pilot_cur_point_workbook.py'
```

### 4.2 本次作为复用关系核查的脚本

#### 3. `scripts/build_haixiang_jikong_merged_points.py`

路径：

- [build_haixiang_jikong_merged_points.py](/mnt/c/Users/何峰/Desktop/国电投江苏数据治理/scripts/build_haixiang_jikong_merged_points.py:1)

作用：

- 该脚本是 `收资分析/海翔如海风电/集控侧合并.xlsx` 的生成来源
- 本次未重新执行
- 但本次交付明确复用了它的既有输出结果

#### 4. `scripts/compare_louwang_control_point_matches.py`

路径：

- [compare_louwang_control_point_matches.py](/mnt/c/Users/何峰/Desktop/国电投江苏数据治理/scripts/compare_louwang_control_point_matches.py:1)

作用：

- 该脚本是 `收资分析/楼王/楼王光伏/楼王集控点匹配核对结果.xlsx` 的生成来源
- 本次未重新执行
- 但本次对该结果文件做了辅助核查，确认它没有保留 `出线柜P` 这条的等价映射

### 4.3 本次审阅过但未直接纳入交付链的脚本

#### 5. `scripts/compare_haixiang_control_station_points.py`

路径：

- [compare_haixiang_control_station_points.py](/mnt/c/Users/何峰/Desktop/国电投江苏数据治理/scripts/compare_haixiang_control_station_points.py:1)

作用：

- 用于理解海翔既有点表比对逻辑和字段口径
- 本次未直接执行
- 最终交付没有直接依赖其输出

#### 6. `scripts/extract_station_association_details.py`

路径：

- [extract_station_association_details.py](/mnt/c/Users/何峰/Desktop/国电投江苏数据治理/scripts/extract_station_association_details.py:1)

作用：

- 用于参考此前仓库里已有的 Excel 输出组织方式
- 本次未直接执行
- 最终交付没有直接依赖其输出


## 5. 验证情况

本次已完成以下检查：

- `python3 -m py_compile scripts/generate_pilot_cur_point_workbook.py tests/test_generate_pilot_cur_point_workbook.py`
- `python3 -m unittest discover -s tests -p 'test_generate_pilot_cur_point_workbook.py'`
- 真实输入上成功生成 `试点三条CUR证据链结果表.xlsx`
- 抽查 `结果表` 共 3 行
- 抽查 `证据表` 共 12 行

抽查结果如下：

- `CUR_022` -> `dyyc.xlsx` -> `#1主变220千伏测控_测量_线路1测量有功功率` -> `已确认`
- `CUR_037` -> `集控侧合并.xlsx` -> `220kV翔蓬26S4线有功功率P/值` -> `已确认`
- `CUR_053` -> `lwyc.xlsx` -> `出线柜P` -> `已确认`


## 6. 当前结论

当前试点三条 `CUR` 已形成可复核的证据链结果表，可以直接作为后续链路验证和业务确认的底稿继续使用。

同时需要保留一条口径说明：

- 海翔本次是复用既有合并结果直接确认
- 楼王虽然也复用了既有核对结果做辅助核查，但最终仍以试点原始测点表的精确命中作为结论依据

后续若继续扩范围，建议不要直接复制本次脚本去覆盖全站，而是先确认是否仍保持“少量试点链路验证”的工作模式。
