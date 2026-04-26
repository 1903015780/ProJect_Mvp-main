● 我直接过一遍实施前的硬 eng review，不走多轮 AskUserQuestion（这次上下文里来回拍会吃光带宽）。聚 
  焦真能在实施时咬你一口的点，按优先级给结论，每条带 file:line + 置信度 +                         
  建议动作。你挑需要讨论的回我就行。                                                              
                                                                                                    先做 Step 0 快检——                                                                                                                                                                                
  Searched for 4 patterns, read 1 file, listed 1 directory (ctrl+o to expand)                     
                                                                                                  
● schema 核对完，直接给硬结论。按实施前必须改的严重度分级，每条有 file:line 证据 + 置信度。
                                                                                                  
  ---
  架构/数据层 Review                                                                              
                                                                                                  
  P0-1 闭环证据 SQL 大面积打错字段 —— 不改就跑不通                                                
                                                                                                    置信度 10/10                                                                                    
                                                                                                    计划里的 std_point_evidence join 假设了两个不存在的列，且 cfg_indicator 的中文名列名错了：         
  计划写的: ci.name_zh                                                                              schema 真实情况: cfg_indicator.indicator_name                                                   
  证据: schema/init_db.sql:628                                                                    
  ────────────────────────────────────────                                                        
  计划写的: ev.device_name / ev.signal_name
  schema 真实情况: std_point_evidence 根本没有这两列；它是 4 层证据明细表，只有                   
    layer/source_file/match_value/note/verdict/confidence                                           证据: schema/init_db.sql:791-805                                                                
  ────────────────────────────────────────                                                        
  计划写的: LEFT JOIN std_point_evidence ev ON ev.point_id = lin.source_point_id
  schema 真实情况: std_point_evidence 每个 point_id 有 4                                              条记录（SPIC桥接/CUR明细/候选测点/辅助复用），这样 join 会扇出，最终返回 3×4=12 行而不是 3 行
  证据: schema/init_db.sql:810-831                                                                
                                                                                                  
  真相：device_name / signal_name / rdf_id / local_point_no / bay_name 在 std_point_catalog         上（schema/init_db.sql:702-706），不是 evidence 表。CLAUDE.md 原文也是这么说的，是计划误读了。
                                                                                                    改法：把闭环证据 SQL 改成                                                                         LEFT JOIN std_point_catalog pc ON pc.point_id = lin.source_point_id
  -- 用 pc.device_name / pc.signal_name / pc.rdf_id / pc.local_point_no / pc.bay_name             
  std_point_evidence 这张表本次完全不用（它是证据明细溯源，不是身份卡）。证据链层数可以独立用     
  SELECT COUNT(DISTINCT layer) FROM std_point_evidence WHERE point_id=? GROUP BY point_id         
  做一个额外 KPI（"证据层数 ≥4" 是 CUR 质量标志）。                                                                                                                                                 
  ---                                                                                             
  P0-2 cfg_indicator 复合主键被忽略 —— v2 上线会扇出
                                                                                                    置信度 9/10
                                                                                                    cfg_indicator PK 是 (indicator_code, version_no)（schema/init_db.sql:648），已有三条 TRD          系列。计划的 join 只用了 indicator_code：
  JOIN cfg_indicator ci ON ci.indicator_code = lr.indicator_code                                  
  ts_indicator_result 本身带 version_no（line 977），且定义了 FK (indicator_code, version_no) →   
  cfg_indicator。必须带上：
  JOIN cfg_indicator ci ON ci.indicator_code = lr.indicator_code                                                         AND ci.version_no     = lr.version_no    
  现在看似对是因为 TRD-001 只有 v1；一旦第二个版本挂上，每行会重复。                                                                                                                                
  ---                                                                                               P0-3 指标 unit 取错源 —— 页面数字与单位不匹配                                                   
                                                                                                    置信度 9/10                                                                                     
                                                                                                    - cfg_indicator.unit for TRD-001 = 'kW'（schema/init_db.sql:664）                                 - ts_indicator_result 每行自带 unit VARCHAR NOT NULL（schema/init_db.sql:983）
  - CLAUDE.md 规则：ts_raw_value 标准化到 MW；TRD-001 formula = IDENTITY(PRIMARY) → 结果单位实际是   MW                                                                                               - 三个 PRIMARY 点 std_point_catalog.unit 也都是 'kW'（:723/734/745）                            
                                                                                                    结论：cfg_indicator.unit 是"指标配置的声明单位"，ts_indicator_result.unit                         是"这一批实际计算用的单位"，两者会漂移。闭环证据卡必须用 lr.unit（行级单位）而不是              
  ci.unit（配置单位），否则你拿着 kW 的配置单位去标 MW 的真值，领导看到 "0.15 kW" 会以为电站坏了。

  改法：API 返回 unit: lr.unit，并在 UI 旁边小字标一行"指标声明单位：{ci.unit}"，不一致时打         badge。
                                                                                                  
  ---                                                                                             
  P1-4 md_status='PUBLISHED' 过滤项——主数据表可能没这列
                                                                                                    置信度 6/10（中等，需验证）
                                                                                                    计划 SQL 里 5 处写了 WHERE                                                                        md_status='PUBLISHED'（md_unit/md_station/md_site_phase/md_equipment），但我在刚才的 CREATE
  TABLE 概览里没看到这些表的列定义。需要实施前 grep 确认这列存在。如果不存在，SQL                 
  会炸；如果存在但当前数据都是 NULL，KPI 全 0。                                                   

  改法：实施第一步先 grep -n "md_status" schema/init_db.sql 核对。如果本项目约定就是                status='ACTIVE' 或者干脆无状态列（seed 已 PUBLISHED），把 WHERE 去掉。
                                                                                                  
  ---                                                                                             
  P1-5 dict_code 计数不过滤
                                                                                                    置信度 7/10
                                                                                                    计划 COUNT(*) FROM dict_code 直接数全部。dict_code 一般有 status 或                               is_active。如果有已停用的码值，KPI 数字就偏大。动作：确认 schema 后决定是否加 WHERE 
  status='ACTIVE'，并在页面副标题注明"含历史码值"或"仅启用码值"。                                 
                                                                                                  
  ---
  P1-6 单点 API 失败即整页挂
                                                                                                    置信度 9/10
                                                                                                    /api/asset-map/overview 把 5 个模块打成一个 payload。任何一个 SQL 失败（比如 P0-1 的 join         扇出），整个 API 500，页面白屏。领导点进来的第一眼成空态——这比"主数据 tab 作默认"更糟。
                                                                                                    改法：后端 asset_map_api.py 里每段查询单独 try/except，失败段返回 { error: '...', fallback: null   }，前端对每张卡独立处理降级。这是 5 行代码的事，代价极低，收益大。
                                                                                                  
  ---                                                                                             
  代码/健壮性
                                                                                                  
  P1-7 onNavigate 带 URL 同步——偷偷扩大了 scope
                                                                                                    置信度 8/10                                                                                     
                                                                                                    计划 App.tsx 修改点第 342 行（plan 里的 ### App.tsx 修改点明细 下面）："实现时顺便同步 URL        query"。当前 setActiveView 只是 useState setter，没有 history API 集成。要同步 URL
  query，需要引入 useSearchParams 或手写 history.replaceState——这会改到 4 个现有 tab              
  的行为，绝对不是"顺便"。                                                                        

  改法：URL sync 明确拆成另一个 TODO，不混进本次 PR。v1 就用 in-memory 状态切换；或者只在           asset-map 自己内部做 ?view=asset-map，不动其他 tab。
                                                                                                  
  ---                                                                                             
  P1-8 默认视图改动的回归面没被覆盖
                                                                                                    置信度 8/10
                                                                                                    计划 Risks 列了"测试/书签假设默认是主数据 tab"，但没在任务清单里写"跑一遍 pytest                  tests/test_frontend_runtime_server.py 看哪些挂了"。当前 git status 显示
  tests/test_frontend_runtime_server.py                                                           
  有未提交改动（M），说明这文件近期就在动。动作：把"核对并更新现有 frontend test                  
  对默认视图的断言"作为显式任务，不是 Risk 后缀。

  ---
  测试
      
  P0-9 测试覆盖严重不足
                                                                                                    置信度 10/10
                                                                                                    计划只加 1 个 happy path 测试。真实的覆盖洞：                                                      
  ┌──────────────────────────────────────────────┬──────┬─────────────────────────────────────┐     │                     分支                     │ 覆盖 │                影响                 │   
  ├──────────────────────────────────────────────┼──────┼─────────────────────────────────────┤   
  │ 空库（只跑 00_init_mdm.py --reset）          │ ❌   │ 领导打开空态，证据卡崩溃            │   
  ├──────────────────────────────────────────────┼──────┼─────────────────────────────────────┤
  │ 主数据已加载但无 ts_indicator_result         │ ❌   │ lr.rn=1 没有匹配，闭环卡 3 张全空   │   
  ├──────────────────────────────────────────────┼──────┼─────────────────────────────────────┤     │ ts_indicator_lineage 无 PRIMARY 角色（比如   │ ❌   │ LEFT JOIN 后                        │   
  │ role='SECONDARY')                            │      │ source_point_id=NULL，前端需处理    │     ├──────────────────────────────────────────────┼──────┼─────────────────────────────────────┤
  │ std_point_catalog.device_name 为             │      │                                     │   
  │ NULL（CUR_053 楼王 bay_name 为 NULL 见       │ ❌   │ 回退逻辑要显式                      │     │ :747）                                       │      │                                     │
  ├──────────────────────────────────────────────┼──────┼─────────────────────────────────────┤   
  │ /api/asset-map/overview 某段 SQL 报错        │ ❌   │ 上面 P1-6 的降级路径                │   
  ├──────────────────────────────────────────────┼──────┼─────────────────────────────────────┤     │ 前端组件 render                              │ ❌   │ 完全没加                            │
  └──────────────────────────────────────────────┴──────┴─────────────────────────────────────┘                                                                                                     
  改法：增补 4 个后端测试 + 1 个前端 smoke。成本在 CC 下大概 15 分钟。不 boil                       这个湖，演示那天真的会坐过山车。                                                                
                                                                                                  
  ---                                                                                             
  性能（低优先级）
  
  P2-10 ts_raw_value COUNT(*)
                                                                                                    置信度 6/10                                                                                                                                                                                         数据流动漏斗第 3 段是 (SELECT COUNT(*) FROM ts_raw_value)。TRD-001                                当前样本量小（几千行），没问题。但一旦接入更多历史或其他指标，这里会线性增长。
                                                                                                    改法：v1 不动；v2 若 ts_raw_value > 10M 行，改用 duckdb_metadata 或维护一个 ts_raw_value_stats    表。
                                                                                                    ---                                                                                               设计文档（docs/5前端设计/1资产地图.md）同步修正
                                                                                                  
  同一份文档里的 SQL 也犯了 P0-1/P0-2/P0-3 的错（行                                               
  270-287）。需要在落地前一起修掉——否则文档成为错误信息源。                                                                                                                                         
  ---                                                                                             
  完成摘要                                                                                        
          
  - Step 0 (Scope)：范围可接受（标配版），无需缩减
  - Architecture：3 个 P0（SQL 字段错、复合主键、unit 源头错）+ 3 个 P1                           
  - Code Quality：2 个 P1（URL 同步越界、默认视图回归）                                           
  - Tests：1 个 P0（覆盖严重不足）+ 4 个显式补丁                                                  
  - Performance：1 个 P2（deferred to v2）                                                          - NOT in scope：URL sync / 其他指标 / ts_raw_value 性能优化                                     
  - What already exists：master_data_api.py 模板 / QualityCheckPage.tsx 模式 / page-stat-strip    
  CSS——都是可复用的，计划已注明                                                                     - Outside voice：跳过（这轮错误是 schema 记错，本地核对就够）                                   
  - Verdict：NOT CLEARED — 3 个 P0 必须改 SQL 才能进实施                                          
                                                                                                    ---                                                                                             
  最小必要动作（按优先级）                                                                                                                                                                          
  1. 改 plan 和 design doc 的闭环证据 SQL：把 std_point_evidence.device_name/signal_name 换成
  std_point_catalog.device_name/signal_name；cfg_indicator.name_zh 换成 indicator_name；加          version_no 到 join；unit 从 lr.unit 取                                                          
  2. 加 md_status 列存在性核对作为实施第 1 步                                                     
  3. 拆单点 API 为每段独立容错（后端一行 try/except + 前端每卡独立降级）                          
  4. 移除 URL sync 这个隐形 scope，写进 TODO                                                      
  5. 补 4 个测试：空库 / 指标无结果 / lineage 无 PRIMARY / device_name 为 NULL 的 fallback        
                                                                                                    你要我现在直接把 P0-1/2/3 的 SQL 修正改写进 docs/5前端设计/1资产地图.md 第 4.4 节和 plan          文件吗？还是你想先逐条看我列的 P1 项再决定？ 