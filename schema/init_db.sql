-- =============================================================================
-- ProJect_Mvp — 本地数据链路验证 Phase 1
-- 文件：schema/init_db.sql
-- 作用：建表 + 初始码值 + 试点主数据
-- 执行方式：duckdb data/db/local.duckdb < schema/init_db.sql
-- 约束：
--   1. 所有主数据扩展都通过本文件重建，不对 DuckDB 直接 ALTER
--   2. Phase A 主数据采用“组织/场站/分期 + 设备单表”模型
--   3. 新增表均带 batch_id / created_at 字段
-- =============================================================================


-- =============================================================================
-- PART 1：字典/配置层
-- =============================================================================

CREATE TABLE IF NOT EXISTS dict_code (
    dict_type    VARCHAR NOT NULL,
    dict_code    VARCHAR NOT NULL,
    dict_name    VARCHAR NOT NULL,
    dict_name_en VARCHAR,
    parent_code  VARCHAR,
    sort_order   INTEGER DEFAULT 0,
    is_active    BOOLEAN DEFAULT TRUE,
    remark       VARCHAR,
    PRIMARY KEY (dict_type, dict_code)
);

INSERT OR REPLACE INTO dict_code VALUES
    ('STATION_TYPE', 'WIND', '风电', 'Wind Power', NULL, 1, TRUE, NULL),
    ('STATION_TYPE', 'PV', '光伏', 'Photovoltaic', NULL, 2, TRUE, NULL),
    ('STATION_TYPE', 'STORAGE', '储能', 'Energy Storage', NULL, 3, TRUE, NULL),

    ('EQUIP_TYPE', 'BOOSTER_SUB', '升压站', 'Booster Substation', NULL, 1, TRUE, 'Sheet-4'),
    ('EQUIP_TYPE', 'FEEDER', '馈线/集电线路', 'Feeder Line', NULL, 2, TRUE, 'Sheet-5'),
    ('EQUIP_TYPE', 'MAIN_TRANS', '主变/站变/电抗器', 'Transformer and Reactor', NULL, 3, TRUE, 'Sheet-6'),
    ('EQUIP_TYPE', 'SVG', 'SVG', 'Static Var Generator', NULL, 4, TRUE, 'Sheet-7'),
    ('EQUIP_TYPE', 'WIND_TURBINE', '风机', 'Wind Turbine', NULL, 5, TRUE, 'Sheet-8'),
    ('EQUIP_TYPE', 'BOX_TRANS', '箱变', 'Box Transformer', NULL, 6, TRUE, 'Sheet-9'),
    ('EQUIP_TYPE', 'INVERTER', '逆变器', 'Inverter', NULL, 7, TRUE, 'Sheet-10'),
    ('EQUIP_TYPE', 'DC_COMBINER', '直流汇流箱', 'DC Combiner Box', NULL, 8, TRUE, 'Sheet-11'),
    ('EQUIP_TYPE', 'AC_COMBINER', '交流汇流箱', 'AC Combiner Box', NULL, 9, TRUE, 'Sheet-12'),
    ('EQUIP_TYPE', 'DC_SYSTEM', '直流/UPS系统', 'DC and UPS System', NULL, 10, TRUE, 'Sheet-13'),
    ('EQUIP_TYPE', 'LV_SYSTEM', '400V站用电系统', 'Low Voltage System', NULL, 11, TRUE, 'Sheet-14'),
    ('EQUIP_TYPE', 'AUTO_SYS', '综合自动化系统', 'Automation System', NULL, 12, TRUE, 'Sheet-15'),
    ('EQUIP_TYPE', 'WEATHER', '气象设备', 'Weather Device', NULL, 13, TRUE, 'Sheet-16'),
    ('EQUIP_TYPE', 'ENERGY_STORAGE', '储能系统', 'Energy Storage System', NULL, 14, TRUE, 'Sheet-17'),
    ('EQUIP_TYPE', 'FAULT_RECORDER', '故障录波装置', 'Fault Recorder', NULL, 15, TRUE, 'Sheet-18'),
    ('EQUIP_TYPE', 'BREAKER', '断路器', 'Circuit Breaker', NULL, 16, TRUE, '保留扩展'),
    ('EQUIP_TYPE', 'WIND_MAST', '测风塔', 'Wind Mast', NULL, 17, TRUE, '保留扩展'),

    ('POINT_TYPE', 'YC', '遥测', 'Telemetry', NULL, 1, TRUE, '模拟量'),
    ('POINT_TYPE', 'YX', '遥信', 'Telesignal', NULL, 2, TRUE, '状态量'),
    ('POINT_TYPE', 'YK', '遥控', 'Telecontrol', NULL, 3, TRUE, '控制量'),
    ('POINT_TYPE', 'YM', '遥脉', 'Telepulse', NULL, 4, TRUE, '脉冲量；参照 ym.xlsx 的“遥脉ID”口径'),

    ('POINT_ROLE', 'PRIMARY', '主测点', 'Primary', NULL, 1, TRUE, '直接贡献计算值'),
    ('POINT_ROLE', 'DEDUCT', '扣减测点', 'Deduction', NULL, 2, TRUE, '公式中取负值'),

    ('SOURCE_SYS', 'JIKONG', '集控', 'Local Control', NULL, 1, TRUE, NULL),
    ('SOURCE_SYS', 'DIAODU', '调度', 'Dispatch', NULL, 2, TRUE, NULL),
    ('SOURCE_SYS', 'EMS', 'EMS', 'EMS', NULL, 3, TRUE, NULL),
    ('SOURCE_SYS', 'SCADA', 'SCADA', 'SCADA', NULL, 4, TRUE, NULL),

    ('DATA_SOURCE', 'HISTORICAL', '历史数据', 'Historical', NULL, 1, TRUE, NULL),
    ('DATA_SOURCE', 'TIMESERIES', '时序数据', 'Time Series', NULL, 2, TRUE, NULL),

    ('VALUE_TYPE', 'RAW', '原始值', 'Raw', NULL, 1, TRUE, NULL),
    ('VALUE_TYPE', 'COMPUTED', '计算值', 'Computed', NULL, 2, TRUE, NULL),

    ('QC_RULE', 'NULL_CHECK', '空值检查', 'Null Check', NULL, 1, TRUE, NULL),
    ('QC_RULE', 'RANGE_CHECK', '范围检查', 'Range Check', NULL, 2, TRUE, NULL),
    ('QC_RULE', 'DUP_TS', '重复时间戳', 'Duplicate Timestamp', NULL, 3, TRUE, NULL),
    ('QC_RULE', 'COVERAGE', '覆盖率检查', 'Coverage Check', NULL, 4, TRUE, NULL),
    ('QC_RULE', 'TS_CONTINUITY', '时序连续性', 'TS Continuity', NULL, 5, TRUE, NULL),

    ('QC_RESULT', 'PASS', '通过', 'Pass', NULL, 1, TRUE, NULL),
    ('QC_RESULT', 'WARN', '告警', 'Warn', NULL, 2, TRUE, NULL),
    ('QC_RESULT', 'FAIL', '失败', 'Fail', NULL, 3, TRUE, NULL),

    ('BATCH_TYPE', 'MDM', '主数据初始化', 'MDM Init', NULL, 1, TRUE, NULL),
    ('BATCH_TYPE', 'MDM_ORG', '组织层主数据导入', 'MDM Org Import', NULL, 2, TRUE, NULL),
    ('BATCH_TYPE', 'MDM_EQUIP', '设备层主数据导入', 'MDM Equipment Import', NULL, 3, TRUE, NULL),
    ('BATCH_TYPE', 'MDM_CHECK', '主数据完整性校验', 'MDM Validation', NULL, 4, TRUE, NULL),
    ('BATCH_TYPE', 'HIST', '历史数据加载', 'Historical Load', NULL, 5, TRUE, NULL),
    ('BATCH_TYPE', 'TS', '时序数据加载', 'Timeseries Load', NULL, 6, TRUE, NULL),
    ('BATCH_TYPE', 'QC', '质量检核', 'Quality Check', NULL, 7, TRUE, NULL),
    ('BATCH_TYPE', 'COMPUTE', '指标计算', 'Compute', NULL, 8, TRUE, NULL),

    ('BATCH_STATUS', 'RUNNING', '运行中', 'Running', NULL, 1, TRUE, NULL),
    ('BATCH_STATUS', 'SUCCESS', '成功', 'Success', NULL, 2, TRUE, NULL),
    ('BATCH_STATUS', 'FAILED', '失败', 'Failed', NULL, 3, TRUE, NULL),

    ('MAP_STATUS', 'CONFIRMED', '已确认', 'Confirmed', NULL, 1, TRUE, '替代 MATCHED；与证据链 verdict 字段对齐'),
    ('MAP_STATUS', 'PENDING', '待核实', 'Pending', NULL, 2, TRUE, NULL),
    ('MAP_STATUS', 'UNMATCHED', '未匹配', 'Unmatched', NULL, 3, TRUE, NULL),

    -- 与 std_point_evidence.layer 直接对齐，码值即业务术语，避免再做映射
    ('EVIDENCE_LAYER', 'SPIC桥接', 'SPIC桥接', 'SPIC Bridge', NULL, 1, TRUE, 'std_point_evidence.layer'),
    ('EVIDENCE_LAYER', 'CUR明细', 'CUR明细', 'CUR Detail', NULL, 2, TRUE, 'std_point_evidence.layer'),
    ('EVIDENCE_LAYER', '候选测点', '候选测点', 'Candidate Point', NULL, 3, TRUE, 'std_point_evidence.layer'),
    ('EVIDENCE_LAYER', '辅助复用', '辅助复用', 'Auxiliary Reuse', NULL, 4, TRUE, 'std_point_evidence.layer'),

    ('CONFIDENCE', '高', '高', 'High', NULL, 1, TRUE, 'std_point_evidence.confidence'),
    ('CONFIDENCE', '中', '中', 'Medium', NULL, 2, TRUE, 'std_point_evidence.confidence'),
    ('CONFIDENCE', '低', '低', 'Low', NULL, 3, TRUE, 'std_point_evidence.confidence'),

    ('MD_STATUS', 'DRAFT', '草稿', 'Draft', NULL, 1, TRUE, NULL),
    ('MD_STATUS', 'MAINTAIN', '维护', 'Maintain', NULL, 2, TRUE, NULL),
    ('MD_STATUS', 'PUBLISHED', '发布', 'Published', NULL, 3, TRUE, NULL),
    ('MD_STATUS', 'INACTIVE', '停用', 'Inactive', NULL, 4, TRUE, NULL),
    ('MD_STATUS', 'ARCHIVED', '归档', 'Archived', NULL, 5, TRUE, NULL),

    ('ENTITY_TYPE', 'U', '三级单位', 'Unit', NULL, 1, TRUE, 'Sheet-1'),
    ('ENTITY_TYPE', 'S', '场站', 'Site', NULL, 2, TRUE, 'Sheet-2'),
    ('ENTITY_TYPE', 'P', '分期分区', 'Phase', NULL, 3, TRUE, 'Sheet-3'),
    ('ENTITY_TYPE', 'BV', '升压站', 'Booster Substation', NULL, 4, TRUE, 'Sheet-4'),
    ('ENTITY_TYPE', 'FD', '馈线及集电线路', 'Feeder', NULL, 5, TRUE, 'Sheet-5'),
    ('ENTITY_TYPE', 'TR', '主变/站变/电抗器', 'Transformer Reactor', NULL, 6, TRUE, 'Sheet-6'),
    ('ENTITY_TYPE', 'SV', 'SVG', 'SVG', NULL, 7, TRUE, 'Sheet-7'),
    ('ENTITY_TYPE', 'WT', '风机', 'Wind Turbine', NULL, 8, TRUE, 'Sheet-8'),
    ('ENTITY_TYPE', 'BT', '箱变', 'Box Transformer', NULL, 9, TRUE, 'Sheet-9'),
    ('ENTITY_TYPE', 'IV', '逆变器', 'Inverter', NULL, 10, TRUE, 'Sheet-10'),
    ('ENTITY_TYPE', 'DC', '直流汇流箱', 'DC Combiner', NULL, 11, TRUE, 'Sheet-11'),
    ('ENTITY_TYPE', 'AC', '交流汇流箱', 'AC Combiner', NULL, 12, TRUE, 'Sheet-12'),
    ('ENTITY_TYPE', 'DU', '直流/UPS系统', 'DC UPS System', NULL, 13, TRUE, 'Sheet-13'),
    ('ENTITY_TYPE', 'LV', '400V站用电系统', 'Low Voltage System', NULL, 14, TRUE, 'Sheet-14'),
    ('ENTITY_TYPE', 'AS', '综合自动化系统', 'Automation System', NULL, 15, TRUE, 'Sheet-15'),
    ('ENTITY_TYPE', 'MT', '气象设备', 'Meteorological Device', NULL, 16, TRUE, 'Sheet-16'),
    ('ENTITY_TYPE', 'ES', '储能系统', 'Energy Storage', NULL, 17, TRUE, 'Sheet-17'),
    ('ENTITY_TYPE', 'FR', '故障录波装置', 'Fault Recorder', NULL, 18, TRUE, 'Sheet-18'),

    ('PROJECT_PHASE', 'IN_WARRANTY', '质保内运行', 'In Warranty Operation', NULL, 1, TRUE, NULL),
    ('PROJECT_PHASE', 'OUT_OF_WARRANTY', '出质保', 'Out Of Warranty', NULL, 2, TRUE, NULL),
    ('PROJECT_PHASE', 'APPROVED', '核准', 'Approved', NULL, 3, TRUE, NULL),
    ('PROJECT_PHASE', 'DESIGN', '设计', 'Design', NULL, 4, TRUE, NULL),
    ('PROJECT_PHASE', 'INSTALLING', '安装', 'Installing', NULL, 5, TRUE, NULL),
    ('PROJECT_PHASE', 'COMMISSIONING', '调试', 'Commissioning', NULL, 6, TRUE, NULL),
    ('PROJECT_PHASE', 'PRELIMINARY', '前期', 'Preliminary', NULL, 7, TRUE, NULL),
    ('PROJECT_PHASE', 'UNDER_CONSTRUCTION', '建设中', 'Under Construction', NULL, 8, TRUE, NULL),
    ('PROJECT_PHASE', 'GRID_CONNECTED', '并网投运', 'Grid Connected', NULL, 9, TRUE, NULL),
    ('PROJECT_PHASE', 'RETROFIT', '改扩建', 'Retrofit', NULL, 10, TRUE, NULL),

    ('ASSET_STATUS', 'IN_OPERATION', '在运', 'In Operation', NULL, 1, TRUE, NULL),
    ('ASSET_STATUS', 'UNDER_CONSTRUCTION', '在建', 'Under Construction', NULL, 2, TRUE, NULL),
    ('ASSET_STATUS', 'RETIRED', '退役', 'Retired', NULL, 3, TRUE, NULL),
    ('ASSET_STATUS', 'STANDBY', '备用', 'Standby', NULL, 4, TRUE, NULL),
    ('ASSET_STATUS', 'MAINTENANCE', '检修', 'Maintenance', NULL, 5, TRUE, NULL),
    ('ASSET_STATUS', 'PRODUCTION', '生产', 'Production', NULL, 6, TRUE, NULL),
    ('ASSET_STATUS', 'ENGINEERING', '工程', 'Engineering', NULL, 7, TRUE, NULL),
    ('ASSET_STATUS', 'SCRAPPED', '废除', 'Scrapped', NULL, 8, TRUE, NULL),

    ('COOLING_TYPE', 'ONAN', 'ONAN', 'ONAN', NULL, 1, TRUE, NULL),
    ('COOLING_TYPE', 'KFAF', 'KFAF', 'KFAF', NULL, 2, TRUE, NULL),
    ('COOLING_TYPE', 'AN_AF', 'AN/AF', 'AN/AF', NULL, 3, TRUE, NULL),
    ('COOLING_TYPE', 'OIL_IMMERSED', '油浸式', 'Oil Immersed', NULL, 4, TRUE, NULL),
    ('COOLING_TYPE', 'WATER_COOLED', '水冷散热', 'Water Cooled', NULL, 5, TRUE, NULL),
    ('COOLING_TYPE', 'AIR_COOLED', '风冷', 'Air Cooled', NULL, 6, TRUE, NULL),
    ('COOLING_TYPE', 'LIQUID_COOLED', '液冷', 'Liquid Cooled', NULL, 7, TRUE, NULL),

    ('LINE_TYPE', 'OUTGOING_LINE', '送出线路', 'Outgoing Line', NULL, 1, TRUE, NULL),
    ('LINE_TYPE', 'COLLECTOR_LINE', '集电线路', 'Collector Line', NULL, 2, TRUE, NULL),
    ('LINE_TYPE', 'GRID_CONNECTION_LINE', '并网出线', 'Grid Connection Line', NULL, 3, TRUE, NULL),
    ('LINE_TYPE', 'SUBMARINE_CABLE', '海缆线路', 'Submarine Cable', NULL, 4, TRUE, NULL),
    ('LINE_TYPE', 'BUSBAR', '母线', 'Busbar', NULL, 5, TRUE, NULL),
    ('LINE_TYPE', 'BUS_COUPLER', '母联分段开关', 'Bus Coupler', NULL, 6, TRUE, NULL),
    ('LINE_TYPE', 'TRUNK_LINE', '汇集线', 'Trunk Line', NULL, 7, TRUE, NULL),

    ('TRANS_TYPE', 'MAIN_TRANSFORMER', '主变', 'Main Transformer', NULL, 1, TRUE, NULL),
    ('TRANS_TYPE', 'HIGH_REACTOR', '高抗', 'High Reactor', NULL, 2, TRUE, NULL),
    ('TRANS_TYPE', 'STATION_SERVICE_TRANSFORMER', '站用变', 'Station Service Transformer', NULL, 3, TRUE, NULL),
    ('TRANS_TYPE', 'LOW_REACTOR', '低抗', 'Low Reactor', NULL, 4, TRUE, NULL),
    ('TRANS_TYPE', 'STANDBY_TRANSFORMER', '站备变', 'Standby Transformer', NULL, 5, TRUE, NULL),

    ('INVERTER_TYPE', 'CENTRAL', '集中式逆变器', 'Central Inverter', NULL, 1, TRUE, NULL),
    ('INVERTER_TYPE', 'STRING', '组串式逆变器', 'String Inverter', NULL, 2, TRUE, NULL),
    ('INVERTER_TYPE', 'DISTRIBUTED', '集散式逆变器', 'Distributed Inverter', NULL, 3, TRUE, NULL),

    ('AUTO_SYS_TYPE', 'BOOSTER_MONITOR', '升压站监控后台', 'Booster Monitoring', NULL, 1, TRUE, NULL),
    ('AUTO_SYS_TYPE', 'WIND_SCADA', '风机scada系统', 'Wind SCADA', NULL, 2, TRUE, NULL),
    ('AUTO_SYS_TYPE', 'POWER_FORECAST', '功率预测系统', 'Power Forecast', NULL, 3, TRUE, NULL),
    ('AUTO_SYS_TYPE', 'AGC_AVC', 'AGC/AVC系统', 'AGC AVC', NULL, 4, TRUE, NULL),
    ('AUTO_SYS_TYPE', 'SVG_MONITOR', 'SVG系统', 'SVG Monitoring', NULL, 5, TRUE, NULL),
    ('AUTO_SYS_TYPE', 'PRIMARY_FREQUENCY', '一次调频系统', 'Primary Frequency Control', NULL, 6, TRUE, NULL),
    ('AUTO_SYS_TYPE', 'WIND_ENERGY_MGMT', '风机能管平台', 'Wind Energy Management', NULL, 7, TRUE, NULL),
    ('AUTO_SYS_TYPE', 'PV_MONITOR', '光伏监控后台', 'PV Monitoring', NULL, 8, TRUE, NULL),

    ('STORAGE_TECH', 'ELECTROCHEMICAL', '电化学储能', 'Electrochemical', NULL, 1, TRUE, NULL),
    ('STORAGE_TECH', 'PHYSICAL', '物理储能', 'Physical', NULL, 2, TRUE, NULL),

    ('BATTERY_TYPE', 'LFP', '磷酸铁锂', 'Lithium Iron Phosphate', NULL, 1, TRUE, NULL),
    ('BATTERY_TYPE', 'LEAD_ACID', '铅酸', 'Lead Acid', NULL, 2, TRUE, NULL),
    ('BATTERY_TYPE', 'LEAD_CARBON', '铅炭', 'Lead Carbon', NULL, 3, TRUE, NULL),
    ('BATTERY_TYPE', 'NMC', '三元', 'NMC', NULL, 4, TRUE, NULL),

    ('VOLTAGE_LEVEL', '0.4', '0.4kV', '0.4kV', NULL, 1, TRUE, 'Sheet-4 低压侧'),
    ('VOLTAGE_LEVEL', '35', '35kV', '35kV', NULL, 2, TRUE, NULL),
    ('VOLTAGE_LEVEL', '110', '110kV', '110kV', NULL, 3, TRUE, NULL),
    ('VOLTAGE_LEVEL', '220', '220kV', '220kV', NULL, 4, TRUE, NULL),
    ('VOLTAGE_LEVEL', '500', '500kV', '500kV', NULL, 5, TRUE, NULL),

    ('PHASE_NO', 'P1', '一期', 'Phase 1', NULL, 1, TRUE, NULL),
    ('PHASE_NO', 'P2', '二期', 'Phase 2', NULL, 2, TRUE, NULL),
    ('PHASE_NO', 'P3', '三期', 'Phase 3', NULL, 3, TRUE, NULL),

    ('INDICATOR_UNIT', 'MW', 'MW', 'Megawatt', NULL, 1, TRUE, NULL),
    ('INDICATOR_UNIT', 'kW', 'kW', 'Kilowatt', NULL, 2, TRUE, NULL),
    ('INDICATOR_UNIT', 'kWh', 'kWh', 'Kilowatt-hour', NULL, 3, TRUE, NULL),
    ('INDICATOR_UNIT', 'MWh', 'MWh', 'Megawatt-hour', NULL, 4, TRUE, NULL),
    ('INDICATOR_UNIT', 'm/s', 'm/s', 'Meter per second', NULL, 5, TRUE, NULL),
    ('INDICATOR_UNIT', 'deg', '°', 'Degree', NULL, 6, TRUE, NULL),
    ('INDICATOR_UNIT', 'degC', '℃', 'Celsius', NULL, 7, TRUE, NULL),
    ('INDICATOR_UNIT', 'pct', '%', 'Percent', NULL, 8, TRUE, NULL),
    ('INDICATOR_UNIT', 'pulse', '脉冲', 'Pulse', NULL, 9, TRUE, NULL),

    ('SAMPLE_FREQ', '1s', '1秒', '1 Second', NULL, 1, TRUE, NULL),
    ('SAMPLE_FREQ', '5min', '5分钟', '5 Minutes', NULL, 2, TRUE, NULL),
    ('SAMPLE_FREQ', '15min', '15分钟', '15 Minutes', NULL, 3, TRUE, NULL),
    ('SAMPLE_FREQ', '1h', '1小时', '1 Hour', NULL, 4, TRUE, NULL),
    ('SAMPLE_FREQ', '1d', '1天', '1 Day', NULL, 5, TRUE, NULL),

    ('INDICATOR_CATEGORY', 'POWER', '功率类', 'Power', NULL, 1, TRUE, NULL),
    ('INDICATOR_CATEGORY', 'ENERGY', '电量类', 'Energy', NULL, 2, TRUE, NULL),
    ('INDICATOR_CATEGORY', 'WEATHER', '气象类', 'Weather', NULL, 3, TRUE, NULL),
    ('INDICATOR_CATEGORY', 'DEVICE', '设备状态类', 'Device', NULL, 4, TRUE, NULL);


-- =============================================================================
-- PART 2：主数据层（MDM）
-- =============================================================================

CREATE TABLE IF NOT EXISTS md_unit (
    md_id               BIGINT PRIMARY KEY,
    md_code             VARCHAR NOT NULL UNIQUE,
    parent_md_code      VARCHAR,
    entity_type         VARCHAR NOT NULL DEFAULT 'U',
    unit_code           VARCHAR,
    unit_full_name      VARCHAR NOT NULL,
    parent_unit_name    VARCHAR,
    unit_level          VARCHAR,
    unit_category       VARCHAR,
    wind_asset_cnt      INTEGER,
    pv_asset_cnt        INTEGER,
    storage_asset_cnt   INTEGER,
    md_status           VARCHAR DEFAULT 'PUBLISHED',
    source_file_version VARCHAR,
    source_sheet        VARCHAR,
    source_row_no       INTEGER,
    batch_id            VARCHAR NOT NULL,
    created_at          TIMESTAMP DEFAULT NOW(),
    updated_at          TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_md_unit_entity_type ON md_unit(entity_type);

INSERT INTO md_unit (
    md_id, md_code, parent_md_code, entity_type, unit_code, unit_full_name,
    parent_unit_name, unit_level, unit_category, wind_asset_cnt, pv_asset_cnt,
    storage_asset_cnt, md_status, source_file_version, source_sheet, source_row_no, batch_id
) VALUES
    (202604160001, '105130', NULL, 'U', '105130', '国电投南通新能源有限公司',
     '江苏公司', '三级单位', '发电', 3, 4, NULL, 'PUBLISHED',
     '楼王海翔大有主数据.xlsx', '1-三级单位信息', 3, 'BATCH-INIT-001'),
    (202604160002, '180947', NULL, 'U', '180947', '上海电力盐城楼王光伏发电有限公司',
     '江苏公司', '三级单位', '发电', NULL, 5, NULL, 'PUBLISHED',
     '楼王海翔大有主数据.xlsx', '1-三级单位信息', 4, 'BATCH-INIT-001'),
    (202604160003, '105104', NULL, 'U', '105104', '国电投江苏新能源有限公司',
     '江苏公司', '三级单位', '发电', 6, 30, 1, 'PUBLISHED',
     '楼王海翔大有主数据.xlsx', '1-三级单位信息', 5, 'BATCH-INIT-001')
ON CONFLICT (md_code) DO UPDATE SET
    md_id = EXCLUDED.md_id,
    parent_md_code = EXCLUDED.parent_md_code,
    entity_type = EXCLUDED.entity_type,
    unit_code = EXCLUDED.unit_code,
    unit_full_name = EXCLUDED.unit_full_name,
    parent_unit_name = EXCLUDED.parent_unit_name,
    unit_level = EXCLUDED.unit_level,
    unit_category = EXCLUDED.unit_category,
    wind_asset_cnt = EXCLUDED.wind_asset_cnt,
    pv_asset_cnt = EXCLUDED.pv_asset_cnt,
    storage_asset_cnt = EXCLUDED.storage_asset_cnt,
    md_status = EXCLUDED.md_status,
    source_file_version = EXCLUDED.source_file_version,
    source_sheet = EXCLUDED.source_sheet,
    source_row_no = EXCLUDED.source_row_no,
    batch_id = EXCLUDED.batch_id,
    updated_at = NOW();

CREATE TABLE IF NOT EXISTS md_station (
    station_code                  VARCHAR PRIMARY KEY,
    md_id                         BIGINT UNIQUE,
    md_code                       VARCHAR NOT NULL UNIQUE,
    site_code                     VARCHAR,
    parent_md_code                VARCHAR,
    entity_type                   VARCHAR NOT NULL DEFAULT 'S',
    unit_id                       BIGINT,
    unit_code                     VARCHAR,
    station_name                  VARCHAR NOT NULL,
    station_name_master           VARCHAR,
    station_type                  VARCHAR,
    station_type_detail           VARCHAR,
    production_type               VARCHAR,
    elec_plant_name               VARCHAR,
    dispatch_code                 VARCHAR,
    dispatch_name                 VARCHAR,
    trading_code                  VARCHAR,
    trading_name                  VARCHAR,
    province_code                 VARCHAR,
    province                      VARCHAR,
    city                          VARCHAR,
    county                        VARCHAR,
    address                       VARCHAR,
    timezone                      VARCHAR,
    longitude                     VARCHAR,
    latitude                      VARCHAR,
    altitude                      DOUBLE,
    neighboring_substation_name   VARCHAR,
    neighboring_substation_voltage VARCHAR,
    cap_approved_mw               DOUBLE,
    cap_dc_mw                     DOUBLE,
    cap_ac_mw                     DOUBLE,
    installed_cap_mw              DOUBLE,
    voltage_high_kv               VARCHAR,
    voltage_low_kv                VARCHAR,
    commission_date               DATE,
    commission_date_full          DATE,
    project_phase                 VARCHAR,
    asset_status                  VARCHAR,
    turbine_cnt                   INTEGER,
    box_trans_cnt                 INTEGER,
    md_status                     VARCHAR DEFAULT 'PUBLISHED',
    source_file_version           VARCHAR,
    source_sheet                  VARCHAR,
    source_row_no                 INTEGER,
    batch_id                      VARCHAR NOT NULL,
    created_at                    TIMESTAMP DEFAULT NOW(),
    updated_at                    TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_md_station_md_code ON md_station(md_code);
CREATE INDEX IF NOT EXISTS ix_md_station_site_code ON md_station(site_code);
CREATE INDEX IF NOT EXISTS ix_md_station_unit_code ON md_station(unit_code);

INSERT INTO md_station (
    station_code, md_id, md_code, site_code, parent_md_code, entity_type,
    unit_id, unit_code, station_name, station_name_master, station_type,
    station_type_detail, production_type, elec_plant_name, dispatch_code,
    dispatch_name, trading_code, trading_name, province_code, province, city,
    county, address, timezone, longitude, latitude, altitude,
    neighboring_substation_name, neighboring_substation_voltage, cap_approved_mw,
    cap_dc_mw, cap_ac_mw, installed_cap_mw, voltage_high_kv, voltage_low_kv,
    commission_date, commission_date_full, project_phase, asset_status,
    turbine_cnt, box_trans_cnt, md_status, source_file_version, source_sheet,
    source_row_no, batch_id
) VALUES
    ('SPICJSCZ012', 202604160004, '30000232', '30000232', '105130', 'S',
     202604160001, '105130', '海翔如东H7', '海翔如海风电', 'WIND',
     '海上风电', '风电', '海翔如东H7风电站', 'SPICJSDD011',
     '海翔如海风电', 'SPICJSJY019', '如东海翔海上风力发电有限公司(风电)', 'JS',
     '江苏省', '南通市', '如东县',
     '江苏省南通市如东县沿海经济开发区海滨三路与集控中心路交叉口', 'UTC+08:00',
     '121.103（陆）\n121.838（海）', '32.528947（陆）\n32.832（海）', 0,
     '蓬树变', '220', 400.0, NULL, NULL, 400.0, '220', '35',
     DATE '2021-06-24', DATE '2021-12-29', 'IN_WARRANTY', 'PRODUCTION',
     100, 100, 'PUBLISHED', '楼王海翔大有主数据.xlsx', '2-新能源场站基础信息',
     3, 'BATCH-INIT-001'),
    ('SPICJSCZ037', 202604160005, '40000798', '40000798', '180947', 'S',
     202604160002, '180947', '楼王光伏', '楼王光伏', 'PV',
     '渔光互补', '光伏', '楼王光伏电站', 'SPICJSDD036',
     '上电楼王光伏', 'SPICJSJY050', '楼王光伏', 'JS',
     '江苏省', '盐城市', '盐都区',
     '江苏省盐城市盐都区顾家园Z01县道旁', 'UTC+08:00',
     '119.76089（陆）', '33.2942（陆）', 0,
     '北龙变', '35', 6.0, NULL, NULL, 6.0, NULL, NULL,
     DATE '2014-12-31', DATE '2014-12-31', 'OUT_OF_WARRANTY', 'PRODUCTION',
     0, 6, 'PUBLISHED', '楼王海翔大有主数据.xlsx', '2-新能源场站基础信息',
     4, 'BATCH-INIT-001'),
    ('SPICJSCZ003', 202604160006, '30000241', '30000241', '105104', 'S',
     202604160003, '105104', '大有风电', '中电大有风电', 'WIND',
     '陆上风电', '风电', '大有风电站', 'SPICJSDD003',
     '中电大有风电', 'SPICJSJY003', '国家电投集团响水新能源有限公司(风电)', 'JS',
     '江苏省', '盐城市', '响水县',
     '江苏省盐城市响水县大有镇康庄八组', 'UTC+08:00',
     '119.8756', '34.3021', 0,
     '滨响变', '220', 126.3, NULL, NULL, 126.3, '220', '0.4',
     DATE '2018-12-01', DATE '2020-12-31', 'IN_WARRANTY', 'PRODUCTION',
     57, 57, 'PUBLISHED', '楼王海翔大有主数据.xlsx', '2-新能源场站基础信息',
     5, 'BATCH-INIT-001')
ON CONFLICT (station_code) DO UPDATE SET
    md_id = EXCLUDED.md_id,
    md_code = EXCLUDED.md_code,
    site_code = EXCLUDED.site_code,
    parent_md_code = EXCLUDED.parent_md_code,
    entity_type = EXCLUDED.entity_type,
    unit_id = EXCLUDED.unit_id,
    unit_code = EXCLUDED.unit_code,
    station_name = EXCLUDED.station_name,
    station_name_master = EXCLUDED.station_name_master,
    station_type = EXCLUDED.station_type,
    station_type_detail = EXCLUDED.station_type_detail,
    production_type = EXCLUDED.production_type,
    elec_plant_name = EXCLUDED.elec_plant_name,
    dispatch_code = EXCLUDED.dispatch_code,
    dispatch_name = EXCLUDED.dispatch_name,
    trading_code = EXCLUDED.trading_code,
    trading_name = EXCLUDED.trading_name,
    province_code = EXCLUDED.province_code,
    province = EXCLUDED.province,
    city = EXCLUDED.city,
    county = EXCLUDED.county,
    address = EXCLUDED.address,
    timezone = EXCLUDED.timezone,
    longitude = EXCLUDED.longitude,
    latitude = EXCLUDED.latitude,
    altitude = EXCLUDED.altitude,
    neighboring_substation_name = EXCLUDED.neighboring_substation_name,
    neighboring_substation_voltage = EXCLUDED.neighboring_substation_voltage,
    cap_approved_mw = EXCLUDED.cap_approved_mw,
    cap_dc_mw = EXCLUDED.cap_dc_mw,
    cap_ac_mw = EXCLUDED.cap_ac_mw,
    installed_cap_mw = EXCLUDED.installed_cap_mw,
    voltage_high_kv = EXCLUDED.voltage_high_kv,
    voltage_low_kv = EXCLUDED.voltage_low_kv,
    commission_date = EXCLUDED.commission_date,
    commission_date_full = EXCLUDED.commission_date_full,
    project_phase = EXCLUDED.project_phase,
    asset_status = EXCLUDED.asset_status,
    turbine_cnt = EXCLUDED.turbine_cnt,
    box_trans_cnt = EXCLUDED.box_trans_cnt,
    md_status = EXCLUDED.md_status,
    source_file_version = EXCLUDED.source_file_version,
    source_sheet = EXCLUDED.source_sheet,
    source_row_no = EXCLUDED.source_row_no,
    batch_id = EXCLUDED.batch_id,
    updated_at = NOW();

CREATE TABLE IF NOT EXISTS md_site_phase (
    md_id               BIGINT PRIMARY KEY,
    md_code             VARCHAR NOT NULL UNIQUE,
    parent_md_code      VARCHAR NOT NULL,
    entity_type         VARCHAR NOT NULL DEFAULT 'P',
    station_code        VARCHAR,
    site_code           VARCHAR,
    unit_code           VARCHAR,
    phase_no            VARCHAR,
    phase_name          VARCHAR NOT NULL,
    phase_name_std      VARCHAR,
    installed_cap_mw    DOUBLE,
    commission_date     DATE,
    project_phase       VARCHAR,
    asset_status        VARCHAR,
    md_status           VARCHAR DEFAULT 'PUBLISHED',
    source_file_version VARCHAR,
    source_sheet        VARCHAR,
    source_row_no       INTEGER,
    batch_id            VARCHAR NOT NULL,
    created_at          TIMESTAMP DEFAULT NOW(),
    updated_at          TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_md_site_phase_site_code ON md_site_phase(site_code);
CREATE INDEX IF NOT EXISTS ix_md_site_phase_station_code ON md_site_phase(station_code);

INSERT INTO md_site_phase (
    md_id, md_code, parent_md_code, entity_type, station_code, site_code, unit_code,
    phase_no, phase_name, phase_name_std, installed_cap_mw, commission_date,
    project_phase, asset_status, md_status, source_file_version, source_sheet,
    source_row_no, batch_id
) VALUES
    (202604160007, 'P000100101', '30000232', 'P', 'SPICJSCZ012', '30000232', '105130',
     'P1', '一期', '一期', 400.0, DATE '2021-06-24', 'IN_WARRANTY', 'PRODUCTION',
     'PUBLISHED', '楼王海翔大有主数据.xlsx', '3-分期分区信息', 3, 'BATCH-INIT-001'),
    (202604160008, 'P000200101', '40000798', 'P', 'SPICJSCZ037', '40000798', '180947',
     'P1', '一期', '一期', 6.0, DATE '2014-12-31', 'OUT_OF_WARRANTY', 'PRODUCTION',
     'PUBLISHED', '楼王海翔大有主数据.xlsx', '3-分期分区信息', 4, 'BATCH-INIT-001'),
    (202604160009, 'P000300101', '30000241', 'P', 'SPICJSCZ003', '30000241', '105104',
     'P1', '一期', '一期', 126.3, DATE '2018-11-10', 'IN_WARRANTY', 'PRODUCTION',
     'PUBLISHED', '楼王海翔大有主数据.xlsx', '3-分期分区信息', 5, 'BATCH-INIT-001')
ON CONFLICT (md_code) DO UPDATE SET
    md_id = EXCLUDED.md_id,
    parent_md_code = EXCLUDED.parent_md_code,
    entity_type = EXCLUDED.entity_type,
    station_code = EXCLUDED.station_code,
    site_code = EXCLUDED.site_code,
    unit_code = EXCLUDED.unit_code,
    phase_no = EXCLUDED.phase_no,
    phase_name = EXCLUDED.phase_name,
    phase_name_std = EXCLUDED.phase_name_std,
    installed_cap_mw = EXCLUDED.installed_cap_mw,
    commission_date = EXCLUDED.commission_date,
    project_phase = EXCLUDED.project_phase,
    asset_status = EXCLUDED.asset_status,
    md_status = EXCLUDED.md_status,
    source_file_version = EXCLUDED.source_file_version,
    source_sheet = EXCLUDED.source_sheet,
    source_row_no = EXCLUDED.source_row_no,
    batch_id = EXCLUDED.batch_id,
    updated_at = NOW();

CREATE TABLE IF NOT EXISTS md_equipment (
    equip_id               VARCHAR PRIMARY KEY,
    md_id                  BIGINT UNIQUE,
    md_code                VARCHAR NOT NULL UNIQUE,
    parent_md_code         VARCHAR,
    entity_type            VARCHAR NOT NULL,
    station_code           VARCHAR NOT NULL,
    site_code              VARCHAR,
    unit_code              VARCHAR,
    phase_md_code          VARCHAR,
    phase_no               VARCHAR,
    equip_type             VARCHAR NOT NULL,
    equip_name             VARCHAR NOT NULL,
    equip_name_std         VARCHAR,
    station_name           VARCHAR,
    erp_kks_code           VARCHAR,
    new_kks_code           VARCHAR,
    manufacturer           VARCHAR,
    model_no               VARCHAR,
    factory_no             VARCHAR,
    manufacture_date       DATE,
    line_type              VARCHAR,
    trans_type             VARCHAR,
    inverter_type          VARCHAR,
    auto_sys_type          VARCHAR,
    storage_tech           VARCHAR,
    battery_type           VARCHAR,
    cooling_type           VARCHAR,
    voltage_level          VARCHAR,
    voltage_high_kv        VARCHAR,
    voltage_low_kv         VARCHAR,
    rated_voltage          VARCHAR,
    max_voltage            VARCHAR,
    rated_current          VARCHAR,
    rated_capacity         DOUBLE,
    rated_power_kw         DOUBLE,
    input_channels         INTEGER,
    max_dc_inputs          INTEGER,
    actual_dc_inputs       INTEGER,
    capacity_kwp           DOUBLE,
    latitude               VARCHAR,
    longitude              VARCHAR,
    altitude               DOUBLE,
    hub_height_m           DOUBLE,
    rotor_diameter_m       DOUBLE,
    cut_in_speed           DOUBLE,
    cut_out_speed          DOUBLE,
    connection_group       VARCHAR,
    neutral_grounding_mode VARCHAR,
    tap_changing_mode      VARCHAR,
    response_speed         VARCHAR,
    related_device_names   VARCHAR,
    md_status              VARCHAR DEFAULT 'PUBLISHED',
    source_file_version    VARCHAR,
    source_sheet           VARCHAR,
    source_row_no          INTEGER,
    batch_id               VARCHAR NOT NULL,
    created_at             TIMESTAMP DEFAULT NOW(),
    updated_at             TIMESTAMP DEFAULT NOW(),
    meta_json              VARCHAR
);

CREATE INDEX IF NOT EXISTS ix_md_equipment_station_code ON md_equipment(station_code);
CREATE INDEX IF NOT EXISTS ix_md_equipment_site_code ON md_equipment(site_code);
CREATE INDEX IF NOT EXISTS ix_md_equipment_parent_md_code ON md_equipment(parent_md_code);
CREATE INDEX IF NOT EXISTS ix_md_equipment_phase_md_code ON md_equipment(phase_md_code);
CREATE INDEX IF NOT EXISTS ix_md_equipment_equip_type ON md_equipment(equip_type);

CREATE TABLE IF NOT EXISTS code_sequence (
    scope_type   VARCHAR NOT NULL,
    scope_code   VARCHAR NOT NULL,
    entity_type  VARCHAR NOT NULL,
    next_seq     INTEGER NOT NULL DEFAULT 1,
    batch_id     VARCHAR NOT NULL,
    created_at   TIMESTAMP DEFAULT NOW(),
    updated_at   TIMESTAMP DEFAULT NOW(),
    PRIMARY KEY (scope_type, scope_code, entity_type)
);

CREATE TABLE IF NOT EXISTS fault_recorder_relation (
    relation_id         VARCHAR PRIMARY KEY,
    fault_recorder_id   VARCHAR NOT NULL,
    related_entity_type VARCHAR,
    related_md_code     VARCHAR,
    related_raw_text    VARCHAR,
    relation_seq        INTEGER,
    batch_id            VARCHAR NOT NULL,
    created_at          TIMESTAMP DEFAULT NOW(),
    updated_at          TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS md_staging (
    staging_id           VARCHAR PRIMARY KEY,
    source_file_version  VARCHAR,
    source_sheet         VARCHAR NOT NULL,
    source_row_no        INTEGER NOT NULL,
    raw_data_json        VARCHAR,
    error_type           VARCHAR,
    error_field          VARCHAR,
    error_value          VARCHAR,
    suggested_action     VARCHAR,
    resolved_at          TIMESTAMP,
    resolved_by          VARCHAR,
    batch_id             VARCHAR NOT NULL,
    created_at           TIMESTAMP DEFAULT NOW(),
    updated_at           TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS md_change_log (
    change_id    VARCHAR PRIMARY KEY,
    table_name   VARCHAR NOT NULL,
    record_id    VARCHAR NOT NULL,
    field_name   VARCHAR NOT NULL,
    old_value    VARCHAR,
    new_value    VARCHAR,
    changed_by   VARCHAR DEFAULT 'pipeline',
    changed_at   TIMESTAMP NOT NULL,
    batch_id     VARCHAR NOT NULL,
    remark       VARCHAR
);


-- =============================================================================
-- PART 3：配置/目录层
-- =============================================================================

CREATE TABLE IF NOT EXISTS cfg_indicator (
    indicator_code      VARCHAR NOT NULL,
    indicator_name      VARCHAR NOT NULL,
    business_domain     VARCHAR,
    indicator_category  VARCHAR,
    unit                VARCHAR,
    unit_canonical      VARCHAR,
    sample_freq         VARCHAR,
    aggregation_method  VARCHAR,
    calc_mode           VARCHAR,
    formula_desc        VARCHAR,
    time_granularity    VARCHAR,
    missing_policy      VARCHAR,
    source_system       VARCHAR,
    owner               VARCHAR,
    status              VARCHAR,
    version_no          VARCHAR NOT NULL,
    effective_from      TIMESTAMP,
    effective_to        TIMESTAMP,
    quality_gate_policy VARCHAR,
    batch_id            VARCHAR NOT NULL,
    created_at          TIMESTAMP DEFAULT NOW(),
    PRIMARY KEY (indicator_code, version_no)
);

INSERT OR REPLACE INTO cfg_indicator (
    indicator_code, indicator_name, business_domain, indicator_category,
    unit, unit_canonical, sample_freq, aggregation_method, calc_mode,
    formula_desc, time_granularity, missing_policy, source_system,
    owner, status, version_no, effective_from, effective_to,
    quality_gate_policy, batch_id
) VALUES
    ('JS-DG-TRD-001', '交易有功功率',
     'TRADING', 'POWER',
     'kW', 'kW', '5min', '直采', 'DIRECT',
     'COMPUTED = IDENTITY(PRIMARY)（直接取 PRIMARY 测点的标准化 RAW 值）',
     '5min', 'BLOCK_IF_PRIMARY_MISSING', 'JIKONG',
     NULL, 'ACTIVE', 'v1', TIMESTAMP '2024-12-09 11:40:00', NULL,
     'BLOCK_ON_ERROR_PASS_WARN', 'BATCH-INIT-001'),
    ('JS-DG-TRD-001-H1', '交易有功功率（1小时汇总）',
     'TRADING', 'POWER',
     'MIXED', 'MIXED', '1h', '派生计算', 'DERIVED',
     'STATION_HOURLY = AVG_1H(TRD-001 station results in kW); TOTAL = SUM(STATION_HOURLY) / 1000',
     '1h', 'BLOCK_IF_UPSTREAM_MISSING', 'JIKONG',
     NULL, 'ACTIVE', 'v1', TIMESTAMP '2024-12-09 12:00:00', NULL,
     'BLOCK_ON_ERROR_PASS_WARN', 'BATCH-INIT-001'),
    ('JS-DG-TRD-002', '交易结算电量',
     'TRADING', 'ENERGY',
     'kWh', 'kWh', '5min', '公式计算', 'FORMULA',
     'COMPUTED = Σ(PRIMARY×系数) + Σ(DEDUCT×负系数)，含脉冲单位换算',
     '5min累计', 'BLOCK_IF_PRIMARY_MISSING', 'JIKONG',
     NULL, 'PLANNED', 'v1', TIMESTAMP '2024-12-09 11:40:00', NULL,
     'BLOCK_ON_ERROR_PASS_WARN', 'BATCH-INIT-001');

CREATE TABLE IF NOT EXISTS std_point_catalog (
    point_id        VARCHAR PRIMARY KEY,
    station_code    VARCHAR NOT NULL,
    md_entity_type  VARCHAR,                    -- 被映射实体类型（U/S/P/...）
    md_code         VARCHAR,                    -- 被映射实体的 md_code
    equip_id        VARCHAR,
    equip_type      VARCHAR,
    point_name_std  VARCHAR NOT NULL,
    point_name_raw  VARCHAR,                    -- 业务别名（来自 SPIC-JS-002 指标名称），非物理信号名
    point_type      VARCHAR,
    source_system   VARCHAR,
    hist_table      VARCHAR,
    hist_field      VARCHAR,
    rt_point_id     VARCHAR,                    -- SCADA 18 位接口 ID，禁止 numeric 中转
    indicator_code  VARCHAR,
    point_role      VARCHAR,
    formula_note    VARCHAR,
    unit            VARCHAR,
    sample_freq     VARCHAR,
    value_min       DOUBLE,
    value_max       DOUBLE,
    -- 物理身份字段（来源：CUR 证据链结果表 候选*列 + 辅助复用 RDF）
    device_name     VARCHAR,                    -- 候选装置名称
    signal_name     VARCHAR,                    -- 候选信号名称（物理信号名）
    rdf_id          VARCHAR,                    -- 候选RDF标识（跨系统稳定 ID）
    local_point_no  VARCHAR,                    -- 候选点号（集控本地编号）
    bay_name        VARCHAR,                    -- 候选间隔对象
    is_verified     BOOLEAN DEFAULT FALSE,
    mapping_status  VARCHAR DEFAULT 'PENDING',  -- CONFIRMED / PENDING / UNMATCHED
    batch_id        VARCHAR NOT NULL
);

-- rt_point_id 真值来源：docs/2原始数据加载/试点三条CUR证据链结果表.xlsx 结果表 R1/R2/R3
-- 旧值（...914624 / ...563664 / ...673792）系 float64 精度污染，已修订为字符串原值
-- 物理身份字段（device_name/signal_name/rdf_id/local_point_no/bay_name）来自结果表"候选*"列
-- 其中 rdf_id：CUR_022/CUR_053 取 辅助复用（dyycb/lwycb）的 RDF；CUR_037 取 主候选 RDF
INSERT OR REPLACE INTO std_point_catalog VALUES
    ('PT-SPICJSCZ003-001',
     'SPICJSCZ003', 'S', '30000241', NULL, NULL,
     '大有风电-交易有功功率', '交易有功功率',
     'YC', 'JIKONG',
     'yc_hs_000364', 'cur_022', '122723132795914622',
     'JS-DG-TRD-001', 'PRIMARY', '直采',
     'kW', '5min', 0.0, 200.0,
     '#1主变220千伏测控',
     '#1主变220千伏测控_测量_线路1测量有功功率',
     'YC03071132710010', '155', NULL,
     TRUE, 'CONFIRMED', 'BATCH-INIT-001'),
    ('PT-SPICJSCZ012-001',
     'SPICJSCZ012', 'S', '30000232', NULL, NULL,
     '海翔如东H7-交易有功功率', '交易有功功率',
     'YC', 'JIKONG',
     'yc_hs_000433', 'cur_037', '122723132795563660',
     'JS-DG-TRD-001', 'PRIMARY', '直采',
     'kW', '5min', 0.0, 200.0,
     'H7海上风电场风机 H7海上风电场/220.220kV翔蓬26S4线',
     '220kV翔蓬26S4线有功功率P/值',
     'YC03072182680010', NULL,
     'H7海上风电场风机 H7海上风电场/220.220kV翔蓬26S4线',
     TRUE, 'CONFIRMED', 'BATCH-INIT-001'),
    ('PT-SPICJSCZ037-001',
     'SPICJSCZ037', 'S', '40000798', NULL, NULL,
     '楼王光伏-交易有功功率', '交易有功功率',
     'YC', 'JIKONG',
     'yc_hs_003145', 'cur_053', '122723132795673808',
     'JS-DG-TRD-001', 'PRIMARY', '直采',
     'kW', '5min', 0.0, 50.0,
     '出线柜', '出线柜P', 'YC03070805150010', '38', NULL,
     TRUE, 'CONFIRMED', 'BATCH-INIT-001'),
    ('PT-SPICJSCZ003-002',
     'SPICJSCZ003', 'S', '30000241', NULL, NULL,
     '大有风电-交易结算电量(主)', '46F2关口表正向有功脉冲值',
     'YC', 'JIKONG',
     'yc_hs_006967', 'cur_087', '170010971832593760',
     'JS-DG-TRD-002', 'PRIMARY', '×1320000×(1-0.000095)',
     'kWh', '5min', 0.0, NULL,
     NULL, NULL, NULL, NULL, NULL,
     TRUE, 'CONFIRMED', 'BATCH-INIT-001'),
    ('PT-SPICJSCZ003-003',
     'SPICJSCZ003', 'S', '30000241', NULL, NULL,
     '大有风电-交易结算电量(扣减)', '陈家港关口表反向有功脉冲值',
     'YC', 'JIKONG',
     'yc_hs_007749', 'cur_041', '122723132796275424',
     'JS-DG-TRD-002', 'DEDUCT', '×(-1)×880000×(1-0.000095)；跨站引用陈家港',
     'kWh', '5min', NULL, NULL,
     NULL, NULL, NULL, NULL, NULL,
     FALSE, 'PENDING', 'BATCH-INIT-001'),
    ('PT-SPICJSCZ012-002',
     'SPICJSCZ012', 'S', '30000232', NULL, NULL,
     '海翔如东H7-交易结算电量', '日累计发电量',
     'YC', 'JIKONG',
     'yc_hs_000845', 'cur_089', '122723132796357104',
     'JS-DG-TRD-002', 'PRIMARY', '日累计发电量×3520000',
     'kWh', '5min', 0.0, NULL,
     NULL, NULL, NULL, NULL, NULL,
     TRUE, 'CONFIRMED', 'BATCH-INIT-001'),
    ('PT-SPICJSCZ037-002',
     'SPICJSCZ037', 'S', '40000798', NULL, NULL,
     '楼王光伏-交易结算电量', '脉冲值',
     'YC', 'JIKONG',
     'yc_hs_000096', 'cur_087', '170010971832584992',
     'JS-DG-TRD-002', 'PRIMARY', '脉冲值×10000；G-02 脉冲单位待确认',
     'kWh', '5min', 0.0, NULL,
     NULL, NULL, NULL, NULL, NULL,
     TRUE, 'CONFIRMED', 'BATCH-INIT-001');

-- =============================================================================
-- std_point_evidence：CUR 测点匹配证据轨迹
-- 来源：docs/2原始数据加载/试点三条CUR证据链结果表.xlsx 证据表 sheet
-- 每个 point_id × 4 证据层（SPIC桥接 / CUR明细 / 候选测点 / 辅助复用）
-- =============================================================================
CREATE TABLE IF NOT EXISTS std_point_evidence (
    evidence_id      VARCHAR PRIMARY KEY,
    point_id         VARCHAR NOT NULL REFERENCES std_point_catalog(point_id),
    layer            VARCHAR NOT NULL,        -- 取值受 dict_code.EVIDENCE_LAYER 约束（SPIC桥接/CUR明细/候选测点/辅助复用）
    source_file      VARCHAR NOT NULL,
    source_sheet     VARCHAR,
    match_method     VARCHAR,
    match_field      VARCHAR,
    match_value      VARCHAR,
    note             VARCHAR,
    verdict          VARCHAR,                 -- 取值受 dict_code.MAP_STATUS 约束（CONFIRMED/PENDING/UNMATCHED）
    confidence       VARCHAR,                 -- 取值受 dict_code.CONFIDENCE 约束（高/中/低）
    batch_id         VARCHAR NOT NULL,
    created_at       TIMESTAMP DEFAULT NOW()
);

INSERT OR REPLACE INTO std_point_evidence
    (evidence_id, point_id, layer, source_file, source_sheet, match_method, match_field, match_value, note, verdict, confidence, batch_id)
VALUES
    ('EV-PT-SPICJSCZ003-001-1', 'PT-SPICJSCZ003-001', 'SPIC桥接',
     'SPIC-JS-002交易单元&调度单元测点_试点场站筛选.xlsx', 'sheet1',
     '历史采样保存域名精确命中', '历史采样保存域名', 'cur_022',
     '遥测ID=其他遥测量表 中电大有风电 #1主变220千伏测控_测量_线路1测量有功功率 值；对应实时接口ID=122723132795914622',
     'CONFIRMED', '高', 'BATCH-INIT-001'),
    ('EV-PT-SPICJSCZ003-001-2', 'PT-SPICJSCZ003-001', 'CUR明细',
     '测点-交易有功功率查询结果导出.xlsx', 'sheet1',
     'CUR列校核', 'CUR_022', 'CUR_022',
     '样本点数=641；起=2024-12-09 11:40:00.000000；止=2024-12-11 17:00:00.000000',
     'CONFIRMED', '高', 'BATCH-INIT-001'),
    ('EV-PT-SPICJSCZ003-001-3', 'PT-SPICJSCZ003-001', '候选测点',
     'dyyc.xlsx', 'sheet1',
     '遥测ID精确命中', '候选主证据',
     '其他遥测量表 中电大有风电 #1主变220千伏测控_测量_线路1测量有功功率 值',
     '装置=#1主变220千伏测控；信号=#1主变220千伏测控_测量_线路1测量有功功率；点号=155；RDF=',
     'CONFIRMED', '高', 'BATCH-INIT-001'),
    ('EV-PT-SPICJSCZ003-001-4', 'PT-SPICJSCZ003-001', '辅助复用',
     'dyycb.xlsx', 'sheet1',
     '标准表命中', '补充标准信息',
     '中电大有风电/#1主变220千伏测控_测量_线路1测量有功功率/遥测值',
     '装置=#1主变220千伏测控；信号=#1主变220千伏测控_测量_线路1测量有功功率；间隔=；RDF=YC03071132710010',
     'CONFIRMED', '高', 'BATCH-INIT-001'),

    ('EV-PT-SPICJSCZ012-001-1', 'PT-SPICJSCZ012-001', 'SPIC桥接',
     'SPIC-JS-002交易单元&调度单元测点_试点场站筛选.xlsx', 'sheet1',
     '历史采样保存域名精确命中', '历史采样保存域名', 'cur_037',
     '遥测ID=其他遥测量表 H7海上风电场 220kV翔蓬26S4线有功功率P 值；对应实时接口ID=122723132795563660',
     'CONFIRMED', '高', 'BATCH-INIT-001'),
    ('EV-PT-SPICJSCZ012-001-2', 'PT-SPICJSCZ012-001', 'CUR明细',
     '测点-交易有功功率查询结果导出.xlsx', 'sheet1',
     'CUR列校核', 'CUR_037', 'CUR_037',
     '样本点数=641；起=2024-12-09 11:40:00.000000；止=2024-12-11 17:00:00.000000',
     'CONFIRMED', '高', 'BATCH-INIT-001'),
    ('EV-PT-SPICJSCZ012-001-3', 'PT-SPICJSCZ012-001', '候选测点',
     '集控侧合并.xlsx', '测点汇总',
     '复用集控侧合并精确命中', '候选主证据',
     '其他遥测量表 H7海上风电场风机 220kV翔蓬26S4线有功功率P 值',
     '装置=H7海上风电场风机 H7海上风电场/220.220kV翔蓬26S4线；信号=220kV翔蓬26S4线有功功率P/值；点号=；RDF=YC03072182680010',
     'CONFIRMED', '高', 'BATCH-INIT-001'),

    ('EV-PT-SPICJSCZ037-001-1', 'PT-SPICJSCZ037-001', 'SPIC桥接',
     'SPIC-JS-002交易单元&调度单元测点_试点场站筛选.xlsx', 'sheet1',
     '历史采样保存域名精确命中', '历史采样保存域名', 'cur_053',
     '遥测ID=其他遥测量表 楼王光伏电站 出线柜P 值；对应实时接口ID=122723132795673808',
     'CONFIRMED', '高', 'BATCH-INIT-001'),
    ('EV-PT-SPICJSCZ037-001-2', 'PT-SPICJSCZ037-001', 'CUR明细',
     '测点-交易有功功率查询结果导出.xlsx', 'sheet1',
     'CUR列校核', 'CUR_053', 'CUR_053',
     '样本点数=641；起=2024-12-09 11:40:00.000000；止=2024-12-11 17:00:00.000000',
     'CONFIRMED', '高', 'BATCH-INIT-001'),
    ('EV-PT-SPICJSCZ037-001-3', 'PT-SPICJSCZ037-001', '候选测点',
     'lwyc.xlsx', 'sheet1',
     '遥测ID精确命中', '候选主证据',
     '其他遥测量表 楼王光伏电站 出线柜P 值',
     '装置=出线柜；信号=出线柜P；点号=38；RDF=',
     'CONFIRMED', '高', 'BATCH-INIT-001'),
    ('EV-PT-SPICJSCZ037-001-4', 'PT-SPICJSCZ037-001', '辅助复用',
     'lwycb.xlsx', 'sheet1',
     '标准表命中', '补充标准信息',
     '楼王光伏电站/出线柜P/遥测值',
     '装置=楼王光伏电站/出线柜P/遥测值；信号=楼王光伏电站/出线柜P/遥测值；间隔=；RDF=YC03070805150010',
     'CONFIRMED', '高', 'BATCH-INIT-001'),
    ('EV-PT-SPICJSCZ037-001-5', 'PT-SPICJSCZ037-001', '辅助复用',
     '楼王集控点匹配核对结果.xlsx', '匹配结果',
     '现有中间产物说明', '备注',
     '现有楼王匹配核对结果未保留该点的等价映射，最终以试点原始测点表精确命中为准。',
     NULL, 'CONFIRMED', '高', 'BATCH-INIT-001');

CREATE TABLE IF NOT EXISTS cfg_indicator_formula_version (
    formula_version_id   VARCHAR PRIMARY KEY,
    indicator_code       VARCHAR NOT NULL,
    version_no           VARCHAR NOT NULL,
    calc_mode            VARCHAR NOT NULL,
    formula_expr         VARCHAR NOT NULL,
    missing_policy       VARCHAR,
    quality_gate_policy  VARCHAR,
    lineage_mode         VARCHAR,
    batch_id             VARCHAR NOT NULL,
    created_at           TIMESTAMP DEFAULT NOW(),
    FOREIGN KEY (indicator_code, version_no)
        REFERENCES cfg_indicator(indicator_code, version_no)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_indicator_formula_version
    ON cfg_indicator_formula_version (indicator_code, version_no);

CREATE TABLE IF NOT EXISTS cfg_indicator_binding (
    binding_id       VARCHAR PRIMARY KEY,
    indicator_code   VARCHAR NOT NULL,
    version_no       VARCHAR NOT NULL,
    scope_type       VARCHAR NOT NULL,
    scope_key        VARCHAR NOT NULL,
    binding_kind     VARCHAR NOT NULL DEFAULT 'point',
    source_indicator_code VARCHAR,
    source_scope_type VARCHAR,
    source_scope_key VARCHAR,
    point_id         VARCHAR REFERENCES std_point_catalog(point_id),
    point_role       VARCHAR NOT NULL,
    hist_table       VARCHAR,
    hist_field       VARCHAR,
    rt_point_id      VARCHAR,
    source_unit      VARCHAR,
    canonical_unit   VARCHAR,
    convert_expr     VARCHAR,
    binding_priority INTEGER DEFAULT 1,
    mapping_status   VARCHAR DEFAULT 'CONFIRMED',
    evidence_ref     VARCHAR,
    batch_id         VARCHAR NOT NULL,
    created_at       TIMESTAMP DEFAULT NOW(),
    FOREIGN KEY (indicator_code, version_no)
        REFERENCES cfg_indicator(indicator_code, version_no)
);

CREATE INDEX IF NOT EXISTS ix_indicator_binding_scope
    ON cfg_indicator_binding (indicator_code, version_no, scope_type, scope_key, point_role, created_at);


-- =============================================================================
-- PART 4：数据层（时序事实表）
-- =============================================================================

CREATE TABLE IF NOT EXISTS ts_raw_value (
    id             VARCHAR PRIMARY KEY,
    station_code   VARCHAR NOT NULL,
    indicator_code VARCHAR NOT NULL,
    point_id       VARCHAR NOT NULL REFERENCES std_point_catalog(point_id),
    hist_table     VARCHAR,
    hist_field     VARCHAR,
    ts             TIMESTAMP NOT NULL,
    value          DOUBLE,
    unit           VARCHAR,
    value_type     VARCHAR NOT NULL,
    data_source    VARCHAR,
    quality_flag   VARCHAR,
    batch_id       VARCHAR NOT NULL,
    created_at     TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ts_station_indicator_ts
    ON ts_raw_value (station_code, indicator_code, ts);

CREATE INDEX IF NOT EXISTS idx_ts_hist_loc
    ON ts_raw_value (hist_table, hist_field, ts);

CREATE TABLE IF NOT EXISTS ts_quality_result (
    check_id       VARCHAR PRIMARY KEY,
    batch_id       VARCHAR NOT NULL,
    station_code   VARCHAR NOT NULL,
    indicator_code VARCHAR NOT NULL,
    point_id       VARCHAR,
    ts             TIMESTAMP,
    check_rule     VARCHAR NOT NULL,
    check_result   VARCHAR NOT NULL,
    check_detail   VARCHAR,
    raw_value      DOUBLE,
    checked_at     TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_qc_station_indicator
    ON ts_quality_result (station_code, indicator_code, check_result);

CREATE TABLE IF NOT EXISTS ts_indicator_result (
    result_id                VARCHAR PRIMARY KEY,
    batch_id                 VARCHAR NOT NULL,
    binding_id               VARCHAR NOT NULL REFERENCES cfg_indicator_binding(binding_id),
    station_code             VARCHAR NOT NULL,
    indicator_code           VARCHAR NOT NULL,
    version_no               VARCHAR NOT NULL,
    scope_type               VARCHAR NOT NULL,
    scope_key                VARCHAR NOT NULL,
    dimension_snapshot_json  VARCHAR,
    ts                       TIMESTAMP NOT NULL,
    value                    DOUBLE,
    unit                     VARCHAR NOT NULL,
    result_status            VARCHAR NOT NULL,
    quality_summary          VARCHAR,
    created_at               TIMESTAMP DEFAULT NOW(),
    FOREIGN KEY (indicator_code, version_no)
        REFERENCES cfg_indicator(indicator_code, version_no)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_indicator_result_binding_ts_batch
    ON ts_indicator_result (batch_id, binding_id, ts);

CREATE INDEX IF NOT EXISTS idx_indicator_result_lookup
    ON ts_indicator_result (indicator_code, station_code, ts);

CREATE TABLE IF NOT EXISTS ts_indicator_lineage (
    lineage_id                VARCHAR PRIMARY KEY,
    result_id                 VARCHAR NOT NULL REFERENCES ts_indicator_result(result_id),
    batch_id                  VARCHAR NOT NULL,
    source_entity_type        VARCHAR NOT NULL,
    source_batch_id           VARCHAR NOT NULL,
    source_result_id          VARCHAR REFERENCES ts_indicator_result(result_id),
    source_indicator_code     VARCHAR,
    source_point_id           VARCHAR REFERENCES std_point_catalog(point_id),
    source_hist_table         VARCHAR,
    source_hist_field         VARCHAR,
    source_ts                 TIMESTAMP NOT NULL,
    source_value              DOUBLE,
    source_unit               VARCHAR,
    normalized_value          DOUBLE,
    role                      VARCHAR,
    transform_expr            VARCHAR NOT NULL,
    applied_formula_fragment  VARCHAR,
    created_at                TIMESTAMP DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_indicator_lineage_result_source
    ON ts_indicator_lineage (result_id, source_entity_type, source_result_id, source_point_id, source_ts);


-- =============================================================================
-- PART 5：追溯层
-- =============================================================================

CREATE TABLE IF NOT EXISTS log_batch (
    batch_id         VARCHAR PRIMARY KEY,
    run_id           VARCHAR NOT NULL,
    batch_type       VARCHAR NOT NULL,
    source_file      VARCHAR,
    data_source      VARCHAR,
    station_codes    VARCHAR,
    indicator_codes  VARCHAR,
    started_at       TIMESTAMP NOT NULL,
    finished_at      TIMESTAMP,
    status           VARCHAR DEFAULT 'RUNNING',
    total_points     INTEGER,
    ok_count         INTEGER,
    err_count        INTEGER,
    note             VARCHAR
);

CREATE TABLE IF NOT EXISTS log_batch_result (
    batch_id                 VARCHAR PRIMARY KEY NOT NULL,
    indicator_code           VARCHAR NOT NULL,
    task_name                VARCHAR NOT NULL,
    result_batch_id          VARCHAR,
    status                   VARCHAR NOT NULL,
    result_row_count         INTEGER,
    result_station_count     INTEGER,
    lineage_row_count        INTEGER,
    result_min_ts            TIMESTAMP,
    result_max_ts            TIMESTAMP,
    result_unit              VARCHAR,
    result_status_summary    VARCHAR,
    step_results_json        VARCHAR,
    acceptance_json          VARCHAR,
    report_path              VARCHAR,
    acceptance_report_path   VARCHAR,
    created_at               TIMESTAMP DEFAULT NOW(),
    FOREIGN KEY (batch_id) REFERENCES log_batch(batch_id)
);

CREATE TABLE IF NOT EXISTS log_quality_batch_result (
    batch_id         VARCHAR PRIMARY KEY NOT NULL,
    task_name        VARCHAR NOT NULL,
    task_type        VARCHAR NOT NULL,
    status           VARCHAR NOT NULL,
    rule_count       INTEGER,
    error_rule_count INTEGER,
    warn_rule_count  INTEGER,
    pass_rule_count  INTEGER,
    hit_row_count    INTEGER,
    summary_json     VARCHAR,
    report_path      VARCHAR,
    created_at       TIMESTAMP DEFAULT NOW(),
    FOREIGN KEY (batch_id) REFERENCES log_batch(batch_id)
);

-- =============================================================================
-- 初始化完成标记
-- =============================================================================
