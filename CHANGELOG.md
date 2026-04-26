# Changelog

## Unreleased

- 主数据页左侧目录扩展为 `1-18` 全量主数据口径，设备主数据单独分组展开，移除了侧栏对象类型圆标并优化长标题截断。
- “当前主数据明细” 抽屉改为只展示真实明细数据：优先读取 DuckDB 行级记录，设备空表时回退到来源 Sheet 的真实明细，不再错误展示字段结构表。
- 主数据页头摘要与文案做了桌面端收敛，设备汇总改为统计 `4-18` 设备主数据明细总量，并修正页头描述区域的宽度自适应与单行省略表现。
- 新增 `pipeline/20_indicator_batch.py` 和 `pipeline/indicator_batch/` 包，提供 `demo`、`run`、`verify`、`backfill` 四个 TRD-001 指标批处理任务。
- 扩展 `schema/init_db.sql`，新增 `cfg_indicator_binding`、`cfg_indicator_formula_version`、`ts_indicator_result`、`ts_indicator_lineage` 四张指标运行表，并补齐 `cfg_indicator` 的版本与运行字段。
- 在 `README.md` 增加 Quick Start，统一指标批处理的首次上手路径与报告输出位置。
