# 数据底座项目

## Quick Start

3 步跑通 TRD-001 指标批处理最短闭环：

```bash
pip install -r requirements.txt
python3 pipeline/00_init_mdm.py --reset
python3 pipeline/20_indicator_batch.py --task demo
```

成功后你应看到：

- `3` 个试点场站的 TRD-001 绑定已注册
- `1923` 条指标结果和 `1923` 条血缘记录已写入 DuckDB
- 结果单位全部为 `MW`
- 报告生成在 `data/output/indicator_batch_report__demo.md`
- 验收报告生成在 `data/output/indicator_acceptance_report__trd001.md`

常用辅助命令：

```bash
python3 pipeline/20_indicator_batch.py --list-tasks
python3 pipeline/20_indicator_batch.py --doctor
python3 pipeline/20_indicator_batch.py --task run
python3 pipeline/20_indicator_batch.py --task verify
python3 pipeline/20_indicator_batch.py --task backfill --from 2024-12-09T11:40:00 --to 2024-12-11T17:00:00
```

fresh-env smoke 自检：

```bash
RUN_FRESH_ENV_SMOKE=1 pytest -q tests/test_indicator_cli_smoke.py
```

## Claude Slash Commands

本仓库当前整理出的项目本地 slash commands 如下：

| 命令 | 作用 |
|---|---|
| `/spic:help` | 查看本仓库的本地命令索引 |
| `/spic:quickstart` | 跑最短 TRD-001 本地闭环 |
| `/spic:master-data` | 重建 schema 并执行 `10/11/12` 主数据链路 |
| `/spic:quality` | 运行测点质量扫描任务 |
| `/spic:indicator` | 运行 TRD-001 批处理、doctor、verify、backfill |
| `/spic:frontend` | 启动或验证前端运行时路径 |

推荐用法：

- 想最快跑通本地闭环：`/spic:quickstart`
- 想重建主数据并做完整校验：`/spic:master-data`
- 想跑测点质量扫描：`/spic:quality`
- 想跑 TRD-001 批处理、doctor、verify、backfill：`/spic:indicator`
- 想启动或验证前端运行时：`/spic:frontend`

## 主数据页面运行

主数据页现在有一条真正的运行时路径，不再只依赖 Vite 中间件临时拼接口。

开发模式，继续用 Vite：

```bash
python3 front-end/runtime_server.py --api-only --port 8787
cd front-end
MASTER_DATA_API_ORIGIN=http://127.0.0.1:8787 npm run dev
```

完整运行时，先打包再用 Python server 同时提供静态页面和 `/api/master-data/*`：

```bash
cd front-end
npm install
npm run build
python3 runtime_server.py --host 127.0.0.1 --port 8787
```

打开 `http://127.0.0.1:8787/` 即可看到页面，`/api/master-data/overview` 和 `/api/master-data/entity?key=station` 会直接从 `data/db/local.duckdb` 读取真实数据。

本仓库当前聚焦两个层次：

1. 一阶段，本地轻量验证  
   先用轻量技术栈把多站标准化方法、三本账、质量检核和指标最短闭环跑通。
2. 后续阶段，试点场站实施  
   在本地验证结论成立后，再推进 5 个试点场站实施与正式技术栈落地。

## 先读什么

- [docs/一阶段本地验证方案.md](docs/一阶段本地验证方案.md)
  当前阶段主文档，定义一阶段定位、边界、技术栈约束、验收标准和后续衔接。
- [CHANGELOG.md](CHANGELOG.md)
  跟踪指标批处理 CLI、schema 和使用入口的对外变更。

## 文档索引

当前真相：
- `docs/一阶段本地验证方案.md`：当前阶段定位、边界和验收口径
- `CHANGELOG.md`：最近新增入口、schema 和运行语义变更
- `AGENTS.md` / `CLAUDE.md`：仓库代理工作约束与当前可执行入口

执行与路线图：
- `一阶段实施步骤.md`：阶段拆分、阻塞项和推进路线
- `docs/4指标加工/指标管理与批处理设计-TRD001样例.md`：TRD-001 指标批处理设计
- `docs/3质量检核/`：测点质量检核框架、规则和 task 设计

历史参考：
- `docs/数据建模设计.md`：一阶段早期 DuckDB 建模探索，非当前 schema 真相
- `docs/试点阶段数据建模设计.md`：试点 5 表草案，非当前运行时表结构
- `TODOS.md`：已确认延期、但后续必须继续推进的工作
- `openspec/config.yaml`：OpenSpec 配置

## 当前阶段结论

当前阶段主线不是正式平台建设，而是先把一阶段本地验证方案钉死。

当前 repo 已落地的主入口是：
- 主数据链路：`00_init_mdm.py` + `10/11/12`
- 历史样例入库：`01_load_historical.py`
- 测点质量扫描：`13_validate_point_quality.py`
- TRD-001 指标样例闭环：`20_indicator_batch.py --task demo`

`02_load_timeseries.py`、`03_quality_check.py`、`04_compute.py`、`05_validate.py` 仍属于路线图里的阶段拆分，不应在文档中写成当前已存在脚本。

在范围内：
- 本地样本接入与组织规范
- 主数据账、标准测点目录账、指标口径账
- 标准化规则与质量检核规则
- 指标最短闭环验证
- 验收输出定义

不在范围内：
- 真实接口联调
- 5 个试点场站正式实施
- 金仓、MinIO、FastAPI、Grafana 等正式技术栈落地
- 实时链路、增量更新、缓存优化
