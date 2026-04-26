# Proposal: stage3-point-quality-extension

**Status:** DRAFT
**Date:** 2026-04-20
**Author:** avalanchexia
**Blocker:** Q1（时序数据入 `ts_raw_value` 后才能执行，可先落 spec + handler 骨架）

## 背景

CLAUDE.md 阶段 3 规格要求 `03_quality_check.py` 对 `ts_raw_value` 跑 5 条规则并写 `ts_quality_result`。
现状 `pipeline/point_quality/` 已实现 21 条规则 + 13 handler，但：
- D 层规则全部读 xlsx，不是 `ts_raw_value` 表
- 结果只渲染 Markdown，不写 `ts_quality_result` 表
- 缺 NULL_CHECK、COVERAGE 两种 handler
- DUP_TS 是单列 `OCCUR_TIME`，未按 `(point_id, ts)` 复合去重

## 决策：路径 B（复用 point_quality）

不写独立 `03_quality_check.py`，在 point_quality 框架内扩展。

### 变更范围

**1. 新增 5 条 rule（D10–D14），target=`ts_raw_value`；本轮落 4 条，D11 挂 Q1**

| id | 规格名 | handler | severity | 本轮 | 说明 |
|---|---|---|---|---|---|
| D10 | NULL_CHECK | `not_null`（扩展支持表查询） | WARN | ✅ | `raw_value IS NULL` |
| D11 | RANGE_CHECK | 新 handler `range_from_rated_capacity` | ERROR | ⏸ Q1 | `md_equipment.rated_capacity` 经核实为 **kW**，而 `ts_raw_value.raw_value` 存 MW，量纲冲突。等 Q1 解除（真实时序入库 + 单位策略定版）后再实施，复刻 D04 的挂起逻辑 |
| D12 | DUP_TS | `duplicate_key`（扩展支持复合键） | ERROR | ✅ | 复合键 `(point_id, ts)` |
| D13 | COVERAGE | 新 handler `coverage_ratio` | WARN | ✅ | 段 = `(point_id, 日历日)`；理论 = `1440 / expected_freq_minutes`（默认 288 点/天 @5min）；阈值 0.8 |
| D14 | TS_CONTINUITY | `timestamp_gaps`（扩展：按 point_id 分组查表） | WARN | ✅ | 间隔 > 2× `expected_freq_minutes` |

**字段名对齐 schema**：规格里的 `rule_code / result / detail` 在 `ts_quality_result` 表里是 `check_rule / check_result / check_detail`，实施时用后者。

**check_id 生成**：`{batch_id}-{rule_id}-{point_id}-{ts_epoch}`（例：`RUN-20260420-090000-PQC-D12-PT-SPICJSCZ003-TRD001-1745049600`）。对于 A/B 层非时序规则，退化为 `{batch_id}-{rule_id}-{row_hash}`。

**2. 新增 `persist_to_db: true` 规则级配置**，触发 handler 把结果写 `ts_quality_result`。
现有 Layer A/B/C/D（xlsx）规则默认 `false`，向后兼容。

**`RuleResult` 扩展**：新增 `persist_rows: list[dict]` 字段，handler 显式填入 `(point_id, ts, check_result, check_detail, raw_value)`。不影响 `sample_rows`（仅供报告）。`_persist.py` 从 `persist_rows` 读并写表。

**3. 新 task `stage3_raw_value_check`**：本轮 `[D10, D12, D13, D14]`；Q1 解除后加入 D11。全部 persist=true。

**4. `cli.py` 打开写模式**：检测到任意 persist 规则时 `duckdb.connect(read_only=False)`。

**5. `report.py` 输出 PASS 率按场站分组**（规格完成标准："各场站 PASS 率"）。

### handler 改造清单

- `not_null.py`：新增 `target_type: table` 分支（现在只处理 catalog）
- `duplicate_key.py`：`key_column: [point_id, ts]` 复合键支持
- `timestamp_gaps.py`：`group_by: point_id` + 读 `ts_raw_value`
- 新增 `coverage_ratio.py`（段 = `(point_id, 日历日)`，参数 `expected_freq_minutes` / `min_ratio`）
- ~~新增 `range_from_rated_capacity.py`~~ → 延后到 Q1 解除
- 新增公共工具 `_persist.py`：统一写 `log_batch`（首次）+ `ts_quality_result`
- `context.py`：`RuleResult` 加 `persist_rows: list[dict]` 字段

## Non-goals

- 不动 D02/D04/D06/D08（xlsx-based 的原有规则保留）
- 不实现"自动删除 ERROR 行"——规格说"标记 WARN，不删除"，所有结果只报不改
- 不覆盖 `04_compute.py` 的过滤逻辑——那是阶段 4 的事，本提案只保证 `ts_quality_result` 有数据可过滤

## 完成标准

- `python -m pipeline.point_quality.cli --task stage3_raw_value_check` 跑通
- `ts_quality_result` 表按 `(check_id)` 唯一写入，batch_id 符合 `RUN-YYYYMMDD-HHMMSS-PQC`，每次运行先写 `log_batch`
- 质量报告显示 3 场站 × 4 规则的 PASS 率（D11 延后）
- 所有 ERROR 行在报告里可定位（point_id + ts + check_detail）

## 任务拆分（每项 ≤ 2 小时）

1. `RuleResult.persist_rows` 字段扩展 + `_persist.py`（含 `log_batch` upsert + `ts_quality_result` 写入 + `check_id` 生成）
2. `not_null.py` 扩展 `target_type: table`（D10 就绪）
3. `duplicate_key.py` 扩展复合键（D12 就绪）
4. 新 handler `coverage_ratio.py`（D13 就绪）
5. `timestamp_gaps.py` 扩展 `group_by: point_id` + 查表（D14 就绪）
6. yaml 新增 D10/D12/D13/D14 + `stage3_raw_value_check` task
7. `cli.py` 读写模式切换 + `report.py` 按场站分组 PASS 率
8. 合成样本数据端到端冒烟（`INSERT INTO ts_raw_value` 造 3 场站样本）
9. **[Q1 解除后]** 新增 `range_from_rated_capacity.py`，yaml 加 D11，真实数据验收

## 风险

- **阶段 2 未完成** → 真实验收阻塞，但 handler 可用合成数据在任务 8 冒烟
- **D11 kW/MW 单位冲突** → 已挂 Q1，不在本轮范围
- **`check_id` 长度** → `PT-SPICJSCZ003-TRD001` 已 22 字符，加 batch_id + ts_epoch 约 80 字符，DuckDB VARCHAR 无长度上限，无风险
