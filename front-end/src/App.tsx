import { startTransition, useDeferredValue, useEffect, useState } from 'react';
import {
  Affix,
  Alert,
  Avatar,
  Badge,
  Button,
  Card,
  ConfigProvider,
  Descriptions,
  Drawer,
  Empty,
  Grid,
  Input,
  Layout,
  Menu,
  Segmented,
  Space,
  Table,
  Tabs,
  Tag,
  Typography,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import {
  ApartmentOutlined,
  AppstoreOutlined,
  BarChartOutlined,
  DatabaseOutlined,
  EllipsisOutlined,
  LinkOutlined,
  QuestionCircleOutlined,
  RadarChartOutlined,
  SafetyCertificateOutlined,
  TableOutlined,
  TranslationOutlined,
  UserOutlined,
} from '@ant-design/icons';
import { PageContainer } from '@ant-design/pro-components';
import zhCN from 'antd/locale/zh_CN';
import {
  getMasterDataEntity,
  getMasterDataOverview,
  type MasterDataDetailPreview,
  type MasterDataEntityDetail,
  type MasterDataEntityResponse,
  type MasterDataEntitySummary,
  type MasterDataFieldMeta,
  type MasterDataOverviewResponse,
} from './api/masterData';
import AssetMapPage from './components/AssetMapPage';
import IndicatorProcessingPage from './components/IndicatorProcessingPage';
import PointsPage from './components/PointsPage';
import QualityCheckPage from './components/QualityCheckPage';

const { Header, Content } = Layout;
const { Search } = Input;
const { Title, Paragraph, Text } = Typography;

type ActiveView = 'asset-map' | 'master-data' | 'points' | 'quality-check' | 'indicator-processing';
type FieldFilter = '全部字段' | '必填字段' | '关系字段' | '追溯字段';
type SelectedFieldContext = {
  field: MasterDataFieldMeta;
  entity: MasterDataEntityDetail;
};
type PreviewRow = Record<string, string | number | boolean | null> & {
  key: string;
};

const fieldFilterOptions: FieldFilter[] = ['全部字段', '必填字段', '关系字段', '追溯字段'];

const topNavigationItems = [
  { key: 'asset-map', label: '资产地图', disabled: false },
  { key: 'master-data', label: '主数据', disabled: false },
  { key: 'points', label: '测点', disabled: false },
  { key: 'quality-check', label: '质量检核', disabled: false },
  { key: 'indicator-processing', label: '指标加工', disabled: false },
] as const;

const topNavigationIcons = {
  'asset-map': <ApartmentOutlined />,
  'master-data': <DatabaseOutlined />,
  points: <RadarChartOutlined />,
  'quality-check': <SafetyCertificateOutlined />,
  'indicator-processing': <BarChartOutlined />,
} as const;

function getInitialEntityKey() {
  const entityKey = new URLSearchParams(window.location.search).get('entity');
  return entityKey ?? 'station';
}

function getInitialView(): ActiveView {
  const view = new URLSearchParams(window.location.search).get('view');
  if (view === 'asset-map') {
    return 'asset-map';
  }
  if (view === 'points') {
    return 'points';
  }
  if (view === 'quality-check') {
    return 'quality-check';
  }
  if (view === 'indicator-processing') {
    return 'indicator-processing';
  }
  return 'asset-map';
}

function getViewportHeight() {
  return typeof window === 'undefined' ? 900 : window.innerHeight;
}

function isCodeLike(fieldName: string) {
  return (
    fieldName.endsWith('_code') ||
    fieldName.endsWith('_id') ||
    fieldName === 'batch_id' ||
    fieldName === 'point_id' ||
    fieldName === 'run_id'
  );
}

function renderFieldValue(fieldName: string, value?: string | number | boolean | null) {
  if (value === undefined || value === null || value === '') {
    return <Text type="secondary">-</Text>;
  }

  if (typeof value === 'boolean') {
    return <Tag color={value ? 'success' : 'default'}>{value ? '是' : '否'}</Tag>;
  }

  if (fieldName === 'entity_type') {
    return <Tag>{String(value)}</Tag>;
  }

  if (isCodeLike(fieldName)) {
    return <Text code>{String(value)}</Text>;
  }

  return <Text>{String(value)}</Text>;
}

function describeBatchNote(note?: string | null) {
  const raw = note?.trim() ?? '';
  if (!raw) {
    return {
      summary: '字段、样例值和关系规则都来自真实库表。',
      raw: '',
    };
  }

  const items = raw
    .split(';')
    .map((item) => item.trim())
    .filter(Boolean);
  if (!items.length) {
    return {
      summary: raw,
      raw,
    };
  }

  const rows = items.reduce((total, item) => {
    const match = item.match(/rows=(\d+)/);
    return total + (match ? Number(match[1]) : 0);
  }, 0);
  const validRows = items.reduce((total, item) => {
    const match = item.match(/nonnull=(\d+)/);
    return total + (match ? Number(match[1]) : 0);
  }, 0);

  const summaryParts = [`覆盖 ${items.length} 个测点源`];
  if (rows > 0) {
    summaryParts.push(`共 ${rows} 行样例`);
  }
  if (validRows > 0) {
    summaryParts.push(`${validRows} 行有效值`);
  }

  return {
    summary: `最近同步${summaryParts.join('，')}。`,
    raw,
  };
}

function getFieldConstraintMessages(field: MasterDataFieldMeta) {
  const messages: string[] = [];

  if (field.keyType === 'PRI') {
    messages.push('当前字段在表结构中定义为主键，页面应优先把它视为对象身份锚点。');
  }
  if (field.keyType === 'UNI') {
    messages.push('当前字段带唯一约束，适合用于核对重复对象或重复映射。');
  }
  if (!field.nullable) {
    messages.push('当前字段定义为 NOT NULL，筛选“必填字段”时会优先出现。');
  }
  if (field.defaultValue) {
    messages.push(`该字段带默认值：${field.defaultValue}`);
  }
  if (field.tags.includes('traceability')) {
    messages.push('该字段属于追溯字段，适合用来定位来源批次、来源行或落库时间。');
  }
  if (!messages.length) {
    messages.push('当前字段没有额外键约束，页面展示以实时样例值和表结构为准。');
  }

  return messages;
}

function getFieldImpactMessages(field: MasterDataFieldMeta) {
  const messages: string[] = [];

  if (field.tags.includes('relation')) {
    messages.push('该字段常用作对象挂接锚点，核对关系错误时应优先看它。');
  }
  if (field.tags.includes('traceability')) {
    messages.push('该字段直接影响批次追溯和问题回查速度。');
  }
  if (field.fieldName === 'station_code') {
    messages.push('站码一旦错配，分期和测点都会挂错对象。');
  }
  if (field.fieldName === 'indicator_code') {
    messages.push('指标编码映射不准，会直接影响指标加工血缘展示。');
  }
  if (!messages.length) {
    messages.push('当前字段主要承担对象描述作用，适合用来做业务核对而不是关系追踪。');
  }

  return messages;
}

function App() {
  const screens = Grid.useBreakpoint();
  const [viewportHeight, setViewportHeight] = useState(getViewportHeight);
  const [activeView, setActiveView] = useState<ActiveView>(getInitialView);
  const [selectedEntityKey, setSelectedEntityKey] = useState(getInitialEntityKey);
  const [selectedFieldContext, setSelectedFieldContext] = useState<SelectedFieldContext | null>(null);
  const [showAllFieldsDrawer, setShowAllFieldsDrawer] = useState(false);
  const [searchKeyword, setSearchKeyword] = useState('');
  const [fieldFilter, setFieldFilter] = useState<FieldFilter>('全部字段');
  const [overview, setOverview] = useState<MasterDataOverviewResponse | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(true);
  const [overviewError, setOverviewError] = useState<string | null>(null);
  const [detailMap, setDetailMap] = useState<Record<string, MasterDataEntityResponse>>({});
  const [detailLoadingMap, setDetailLoadingMap] = useState<Record<string, boolean>>({});
  const [detailErrorMap, setDetailErrorMap] = useState<Record<string, string>>({});
  const deferredSearchKeyword = useDeferredValue(searchKeyword.trim().toLowerCase());

  useEffect(() => {
    const handleResize = () => setViewportHeight(window.innerHeight);
    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function loadOverview() {
      setOverviewLoading(true);
      setOverviewError(null);

      try {
        const payload = await getMasterDataOverview();
        if (cancelled) {
          return;
        }
        setOverview(payload);
      } catch (error) {
        if (cancelled) {
          return;
        }
        setOverviewError(error instanceof Error ? error.message : '主数据概览加载失败。');
      } finally {
        if (!cancelled) {
          setOverviewLoading(false);
        }
      }
    }

    loadOverview();
    return () => {
      cancelled = true;
    };
  }, []);

  const filteredEntities = (overview?.entities ?? []).filter((entity) => {
    if (!deferredSearchKeyword) {
      return true;
    }

    return (
      entity.shortName.toLowerCase().includes(deferredSearchKeyword) ||
      entity.fullName.toLowerCase().includes(deferredSearchKeyword) ||
      entity.entityType.toLowerCase().includes(deferredSearchKeyword) ||
      entity.targetTable.toLowerCase().includes(deferredSearchKeyword)
    );
  });

  useEffect(() => {
    if (!filteredEntities.length) {
      return;
    }

    const stillVisible = filteredEntities.some((entity) => entity.key === selectedEntityKey);
    if (!stillVisible) {
      startTransition(() => {
        setSelectedEntityKey(filteredEntities[0].key);
        setSelectedFieldContext(null);
      });
    }
  }, [filteredEntities, selectedEntityKey]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    params.set('view', activeView);
    const queryString = params.toString();
    const nextUrl = queryString ? `${window.location.pathname}?${queryString}` : window.location.pathname;
    window.history.replaceState({}, '', nextUrl);
  }, [activeView]);

  useEffect(() => {
    if (activeView !== 'master-data') {
      return;
    }
    const params = new URLSearchParams(window.location.search);
    params.set('entity', selectedEntityKey);
    const queryString = params.toString();
    const nextUrl = queryString ? `${window.location.pathname}?${queryString}` : window.location.pathname;
    window.history.replaceState({}, '', nextUrl);
  }, [activeView, selectedEntityKey]);

  useEffect(() => {
    if (!overview?.entities.length || detailMap[selectedEntityKey]) {
      return;
    }

    let cancelled = false;

    async function loadEntityDetail() {
      setDetailLoadingMap((current) => ({ ...current, [selectedEntityKey]: true }));
      setDetailErrorMap((current) => ({ ...current, [selectedEntityKey]: '' }));

      try {
        const payload = await getMasterDataEntity(selectedEntityKey);
        if (cancelled) {
          return;
        }
        setDetailMap((current) => ({ ...current, [selectedEntityKey]: payload }));
      } catch (error) {
        if (cancelled) {
          return;
        }
        setDetailErrorMap((current) => ({
          ...current,
          [selectedEntityKey]: error instanceof Error ? error.message : '当前对象明细加载失败。',
        }));
      } finally {
        if (!cancelled) {
          setDetailLoadingMap((current) => ({ ...current, [selectedEntityKey]: false }));
        }
      }
    }

    loadEntityDetail();
    return () => {
      cancelled = true;
    };
  }, [overview, selectedEntityKey]);

  const currentEntitySummary =
    overview?.entities.find((entity) => entity.key === selectedEntityKey) ?? filteredEntities[0] ?? null;
  const currentEntityPayload = currentEntitySummary ? detailMap[currentEntitySummary.key] : undefined;
  const currentEntity = currentEntityPayload?.entity ?? null;
  const currentFields = currentEntityPayload?.fields ?? [];
  const currentDetailPreview: MasterDataDetailPreview = currentEntityPayload?.detailPreview ?? {
    source: 'empty',
    sourceLabel: '',
    message: '当前对象还没有可展示的明细数据。',
    totalRows: 0,
    columns: [],
    rows: [],
  };
  const currentEntityLoading = Boolean(currentEntitySummary && detailLoadingMap[currentEntitySummary.key]);
  const currentEntityError = currentEntitySummary ? detailErrorMap[currentEntitySummary.key] : '';
  const selectedField = selectedFieldContext?.field ?? null;
  const selectedFieldEntity = selectedFieldContext?.entity ?? currentEntity ?? null;
  const fieldEmptyText =
    currentEntitySummary?.status === 'EMPTY'
      ? '当前对象表为空，字段结构来自真实表定义，但没有行级样例值'
      : '当前对象没有返回字段结构，请检查接口和表定义';
  const summaryStats = [
    { key: 'entityTables', label: '已接入目录项', value: `${overview?.pageStats.entityTables ?? 0} 项` },
    { key: 'stations', label: '场站记录', value: `${overview?.pageStats.stations ?? 0} 条` },
    { key: 'phases', label: '分期记录', value: `${overview?.pageStats.phases ?? 0} 条` },
    { key: 'equipmentRows', label: '设备明细', value: `${overview?.pageStats.equipmentRows ?? 0} 条` },
  ];
  const latestBatch = overview?.pageStats.latestBatch ?? null;
  const latestBatchNote = describeBatchNote(latestBatch?.note);
  const fieldTableScrollY = Math.max(360, Math.floor(viewportHeight * 0.5));
  const previewTableScrollY = Math.max(360, Math.floor(viewportHeight * 0.6));
  const directoryEntities = filteredEntities.filter((entity) => !entity.key.startsWith('equipment::'));
  const equipmentEntities = filteredEntities.filter((entity) => entity.key.startsWith('equipment::'));
  const totalEquipmentEntities = (overview?.entities ?? []).filter((entity) => entity.key.startsWith('equipment::')).length;
  const renderNavigationEntry = (entity: MasterDataEntitySummary, nested = false) => (
    <button
      key={entity.key}
      type="button"
      className={
        selectedEntityKey === entity.key
          ? `master-data-nav-entry master-data-nav-entry-active${nested ? ' master-data-nav-entry-nested' : ''}`
          : `master-data-nav-entry${nested ? ' master-data-nav-entry-nested' : ''}`
      }
      onClick={() => {
        startTransition(() => {
          setSelectedEntityKey(entity.key);
          setSelectedFieldContext(null);
        });
      }}
    >
      <div className="master-data-nav-text">
        <Text>{entity.sourceSheet}</Text>
        <div className="master-data-nav-meta">
          <Badge
            status={entity.status === 'READY' ? 'success' : 'default'}
            text={
              <Text type="secondary" className="master-data-nav-note">
                {entity.shortName} · {entity.recordCount > 0 ? `${entity.recordCount} 条真实记录` : '当前空表'}
              </Text>
            }
          />
        </div>
      </div>
    </button>
  );

  const openFieldDetail = (field: MasterDataFieldMeta, entity: MasterDataEntityDetail) => {
    setSelectedFieldContext({ field, entity });
  };

  const filteredFields = currentFields.filter((field) => {
    if (fieldFilter === '全部字段') {
      return true;
    }
    if (fieldFilter === '必填字段') {
      return field.tags.includes('required');
    }
    if (fieldFilter === '关系字段') {
      return field.tags.includes('relation');
    }
    return field.tags.includes('traceability');
  });

  const fieldColumns: ColumnsType<MasterDataFieldMeta> = [
    {
      title: '字段名',
      dataIndex: 'fieldName',
      key: 'fieldName',
      width: 180,
      fixed: 'left',
      render: (value: string) => <Text code>{value}</Text>,
    },
    {
      title: '中文标签',
      dataIndex: 'label',
      key: 'label',
      width: 160,
    },
    {
      title: '必填',
      key: 'nullable',
      width: 110,
      render: (_, record) => <Tag color={record.nullable ? 'default' : 'red'}>{record.nullable ? '可空' : '必填'}</Tag>,
    },
    {
      title: '键约束',
      dataIndex: 'keyType',
      key: 'keyType',
      width: 120,
      render: (value: MasterDataFieldMeta['keyType']) =>
        value ? <Tag color={value === 'PRI' ? 'processing' : 'gold'}>{value}</Tag> : <Text type="secondary">普通字段</Text>,
    },
    {
      title: '数据类型',
      dataIndex: 'dataType',
      key: 'dataType',
      width: 150,
    },
    {
      title: '样例值',
      dataIndex: 'sampleValue',
      key: 'sampleValue',
      width: 180,
      render: (value, record) => renderFieldValue(record.fieldName, value),
    },
    {
      title: '来源',
      dataIndex: 'source',
      key: 'source',
      width: 220,
      render: (value: string) => <Text type="secondary">{value}</Text>,
    },
    {
      title: '说明',
      dataIndex: 'description',
      key: 'description',
      ellipsis: true,
    },
    {
      title: '详情',
      key: 'detail',
      width: 100,
      render: (_, record) =>
        currentEntity ? (
          <Typography.Link
            onClick={(event) => {
              event.stopPropagation();
              openFieldDetail(record, currentEntity);
            }}
          >
            详情
          </Typography.Link>
        ) : null,
    },
  ];

  const previewColumns: ColumnsType<PreviewRow> = currentDetailPreview.columns.map((column, index) => ({
    title: (
      <div>
        <div>{column.label}</div>
        {column.label !== column.fieldName ? (
          <Text type="secondary" className="all-record-column-field">
            {column.fieldName}
          </Text>
        ) : null}
      </div>
    ),
    dataIndex: column.fieldName,
    key: column.fieldName,
    width: index === 0 ? 220 : 180,
    fixed: index === 0 ? 'left' : undefined,
    render: (value?: string | number | boolean | null) => renderFieldValue(column.fieldName, value),
  }));

  const previewRows: PreviewRow[] = currentDetailPreview.rows.map((row, index) => ({
    key: `${currentEntitySummary?.key ?? 'entity'}-${index}`,
    ...row,
  }));
  const entitySyncNote = describeBatchNote(currentEntity?.latestSyncNote);

  const navigationCard = (
    <Card
      className="master-data-nav-card"
      title={
        <Space>
          <AppstoreOutlined />
          <span>真实数据目录</span>
        </Space>
      }
      extra={
        <Text type="secondary">
          {filteredEntities.length}/{overview?.entities.length ?? 0}
        </Text>
      }
      size="small"
      loading={overviewLoading}
    >
      <Search
        placeholder="搜索对象名称、表名或 entity_type"
        value={searchKeyword}
        allowClear
        onChange={(event) => setSearchKeyword(event.target.value)}
      />
      <div className="master-data-nav-menu">
        {overviewError ? (
          <Alert type="error" showIcon message={overviewError} />
        ) : filteredEntities.length ? (
          <>
            <div className="master-data-nav-section">{directoryEntities.map((entity) => renderNavigationEntry(entity))}</div>
            {equipmentEntities.length ? (
              <div className="master-data-nav-section master-data-nav-section-group">
                <div className="master-data-nav-group-title">
                  <Text>设备主数据（4-18）</Text>
                  <Text type="secondary">
                    {equipmentEntities.length}/{totalEquipmentEntities}
                  </Text>
                </div>
                <div className="master-data-nav-group-list">
                  {equipmentEntities.map((entity) => renderNavigationEntry(entity, true))}
                </div>
              </div>
            ) : null}
          </>
        ) : (
          <Empty
            image={Empty.PRESENTED_IMAGE_SIMPLE}
            description="没有匹配的对象，试试对象名、表名或 entity_type"
          />
        )}
      </div>
    </Card>
  );

  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        token: {
          colorPrimary: '#1677ff',
          colorBgLayout: '#f5f5f5',
          borderRadiusLG: 8,
          controlHeight: 32,
          fontFamily:
            "'Noto Sans SC', 'Noto Sans CJK SC', 'Source Han Sans SC', 'Microsoft YaHei', " +
            "'WenQuanYi Micro Hei', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, " +
            "'Helvetica Neue', Arial, 'Noto Sans', 'PingFang SC', 'Hiragino Sans GB', sans-serif",
          boxShadowTertiary:
            '0 1px 2px rgba(0, 0, 0, 0.03), 0 1px 6px -1px rgba(0, 0, 0, 0.02), 0 2px 4px rgba(0, 0, 0, 0.02)',
        },
      }}
    >
      <Layout className="app-layout">
        <Header className="app-header">
          <div className="app-header-left">
            <div className="app-brand">
              <span className="app-brand-logo">
                <DatabaseOutlined />
              </span>
              <div className="app-brand-title">数据底座</div>
            </div>
            <Menu
              mode="horizontal"
              selectable
              selectedKeys={[activeView]}
              items={topNavigationItems.map((item) => ({
                key: item.key,
                icon: topNavigationIcons[item.key],
                disabled: item.disabled,
                label: item.label,
              }))}
              className="top-navigation"
              onClick={({ key }) => {
                if (
                  key === 'asset-map' ||
                  key === 'master-data' ||
                  key === 'points' ||
                  key === 'quality-check' ||
                  key === 'indicator-processing'
                ) {
                  setActiveView(key);
                }
              }}
            />
          </div>
          <div className="app-header-right">
            <Button type="text" icon={<QuestionCircleOutlined />} className="app-header-action" />
            <Button type="text" icon={<TranslationOutlined />} className="app-header-action" />
            <Button type="text" icon={<EllipsisOutlined />} className="app-header-action" />
            <div className="app-user">
              <Avatar size={32} icon={<UserOutlined />} className="app-user-avatar" />
              <span className="app-user-name">SPIC 江苏</span>
            </div>
          </div>
        </Header>
        <Content className="app-content">
          {activeView === 'asset-map' ? (
            <AssetMapPage onNavigate={setActiveView} />
          ) : activeView === 'points' ? (
            <PointsPage />
          ) : activeView === 'quality-check' ? (
            <QualityCheckPage />
          ) : activeView === 'indicator-processing' ? (
            <IndicatorProcessingPage />
          ) : (
            <PageContainer
              ghost
              title="主数据"
              subTitle="直接读取 DuckDB 库表，查看真实对象、字段结构、样例值和关系口径"
              extra={[]}
              content={
                <div className="page-header-content">
                  <div className="page-header-description">
                    页面直接读取
                    <Text strong> data/db/local.duckdb </Text>
                    的真实表结构和样例记录，用于核对对象定义、关系字段和批次落库结果。默认定位
                    <Text strong> 场站基础</Text>，空表对象会明确显示为空态。
                  </div>
                  <div className="page-stat-strip">
                    {summaryStats.map((item) => (
                      <div key={item.key} className="page-stat-item">
                        <Text type="secondary" className="page-stat-label">
                          {item.label}
                        </Text>
                        <Text className="page-stat-value">{item.value}</Text>
                      </div>
                    ))}
                  </div>
                  <div
                    className={
                      latestBatch?.status === 'SUCCESS' ? 'page-status-strip page-status-strip-success' : 'page-status-strip'
                    }
                  >
                    <div className="page-status-stack">
                      <Space size={12} wrap className="page-status-header">
                        <Tag color={latestBatch?.status === 'SUCCESS' ? 'success' : 'default'}>
                          {latestBatch ? latestBatch.status : '只读核对'}
                        </Tag>
                        <Text strong>
                          {latestBatch
                            ? `最近批次 ${latestBatch.batch_id}`
                            : '当前页面直接回看 DuckDB 实表，不依赖前端静态样例。'}
                        </Text>
                      </Space>
                      <Text type="secondary" className="page-status-note">
                        {latestBatchNote.summary}
                      </Text>
                      {latestBatchNote.raw ? (
                        <details className="batch-note-toggle">
                          <summary>查看原始批次备注</summary>
                          <Text type="secondary" className="page-status-raw">
                            {latestBatchNote.raw}
                          </Text>
                        </details>
                      ) : null}
                    </div>
                  </div>
                </div>
              }
            >
              {!screens.lg ? <div className="mobile-navigation">{navigationCard}</div> : null}

              <div className="master-data-shell">
                {screens.lg ? (
                  <div className="master-data-side">
                    <Affix offsetTop={88}>{navigationCard}</Affix>
                  </div>
                ) : null}

                <div className="master-data-main">
                  <Card title="当前对象概览" className="content-card" loading={currentEntityLoading && !currentEntity}>
                    {currentEntitySummary ? (
                      <>
                        <Descriptions
                          column={screens.xl ? 3 : screens.md ? 2 : 1}
                          size="small"
                          styles={{ label: { width: 120 } }}
                          items={[
                            { key: 'fullName', label: '对象名称', children: currentEntitySummary.fullName },
                            { key: 'entityType', label: 'entity_type', children: <Tag>{currentEntitySummary.entityType}</Tag> },
                            { key: 'sourceSheet', label: '来源口径', children: currentEntitySummary.sourceSheet },
                            {
                              key: 'targetTable',
                              label: '落库表',
                              children: <Text code>{currentEntitySummary.targetTable}</Text>,
                            },
                            { key: 'hierarchy', label: '对象层级', children: currentEntitySummary.hierarchy },
                            { key: 'parentStrategy', label: '挂接方式', children: currentEntitySummary.parentStrategy },
                            { key: 'recordCount', label: '当前规模', children: `${currentEntitySummary.recordCount} 条` },
                            { key: 'batch', label: '最近批次', children: currentEntitySummary.lastSyncBatch },
                            {
                              key: 'status',
                              label: '当前状态',
                              children: (
                                <Space>
                                  <Tag color={currentEntitySummary.status === 'READY' ? 'success' : 'default'}>
                                    {currentEntitySummary.status === 'READY' ? '已加载' : '空表'}
                                  </Tag>
                                </Space>
                              ),
                            },
                          ]}
                        />
                        <div className="entity-summary">
                          <Title level={5}>对象说明</Title>
                          <Paragraph>{currentEntitySummary.summary}</Paragraph>
                          {currentEntity ? (
                            <div className="entity-sync-panel">
                              <Text strong className="entity-sync-title">
                                最近同步说明
                              </Text>
                              <div className="entity-sync-note">
                                <Text>{entitySyncNote.summary}</Text>
                                {entitySyncNote.raw ? (
                                  <details className="batch-note-toggle">
                                    <summary>查看原始批次备注</summary>
                                    <Text type="secondary" className="entity-sync-note-raw">
                                      {entitySyncNote.raw}
                                    </Text>
                                  </details>
                                ) : null}
                              </div>
                            </div>
                          ) : null}
                        </div>
                      </>
                    ) : (
                      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="没有可展示的对象目录，请先检查 DuckDB 初始化结果。" />
                    )}
                  </Card>

                  <Card
                    title="字段明细"
                    className="content-card content-card-table"
                    extra={
                      <Space size={12} wrap className="field-card-actions">
                        <Button icon={<TableOutlined />} onClick={() => setShowAllFieldsDrawer(true)} disabled={!currentEntitySummary}>
                          当前主数据明细
                        </Button>
                        <Segmented<FieldFilter>
                          value={fieldFilter}
                          options={fieldFilterOptions}
                          onChange={(value) => setFieldFilter(value)}
                        />
                      </Space>
                    }
                  >
                    {currentEntityError ? (
                      <Alert type="error" showIcon message={currentEntityError} />
                    ) : (
                      <Table
                        rowKey="key"
                        columns={fieldColumns}
                        dataSource={filteredFields}
                        pagination={false}
                        size="middle"
                        loading={currentEntityLoading && !currentFields.length}
                        scroll={{ x: 1080, y: fieldTableScrollY }}
                        onRow={(record) => ({
                          onClick: () => {
                            if (currentEntity) {
                              openFieldDetail(record, currentEntity);
                            }
                          },
                        })}
                        rowClassName={(record) =>
                          selectedField?.key === record.key && selectedFieldEntity?.key === currentEntity?.key
                            ? 'field-row field-row-active'
                            : 'field-row'
                        }
                        locale={{ emptyText: fieldEmptyText }}
                      />
                    )}
                  </Card>

                  <Card title="关系与规则" className="content-card" loading={currentEntityLoading && !currentEntity}>
                    {currentEntity ? (
                      <Tabs
                        items={[
                          {
                            key: 'relation',
                            label: (
                              <Space size={6}>
                                <LinkOutlined />
                                <span>父子关系</span>
                              </Space>
                            ),
                            children: (
                              <Space direction="vertical" size={12} className="rule-list">
                                {currentEntity.relationNotes.map((item) => (
                                  <Alert key={item} type="info" showIcon message={item} />
                                ))}
                              </Space>
                            ),
                          },
                          {
                            key: 'loadRules',
                            label: '来源与落库规则',
                            children: (
                              <Space direction="vertical" size={12} className="rule-list">
                                {currentEntity.loadRules.map((item) => (
                                  <Alert key={item} type="success" showIcon message={item} />
                                ))}
                              </Space>
                            ),
                          },
                          {
                            key: 'validation',
                            label: '核对重点',
                            children: (
                              <Space direction="vertical" size={12} className="rule-list">
                                {currentEntity.validationFocus.map((item) => (
                                  <Alert key={item} type="warning" showIcon message={item} />
                                ))}
                              </Space>
                            ),
                          },
                        ]}
                      />
                    ) : (
                      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="选择左侧对象后，在这里查看真实关系和核对口径。" />
                    )}
                  </Card>
                </div>
              </div>
            </PageContainer>
          )}
        </Content>
      </Layout>

      {activeView === 'master-data' ? (
        <>
          <Drawer
            title={`${currentEntitySummary?.shortName ?? '对象'}明细值`}
            open={showAllFieldsDrawer}
            width={screens.xxl ? 1440 : screens.xl ? 1280 : screens.lg ? 1080 : '100vw'}
            onClose={() => setShowAllFieldsDrawer(false)}
          >
            <Space direction="vertical" size={16} className="drawer-body">
              <Alert type="info" showIcon message={currentDetailPreview.message} />
              {currentEntitySummary ? (
                <Descriptions
                  bordered
                  size="small"
                  column={screens.lg ? 4 : 2}
                  items={[
                    { key: 'entityType', label: '对象类型', children: <Tag>{currentEntitySummary.entityType}</Tag> },
                    { key: 'entityName', label: '主数据类型', children: currentEntitySummary.fullName },
                    { key: 'targetTable', label: '落库表', children: <Text code>{currentEntitySummary.targetTable}</Text> },
                    { key: 'recordCount', label: '当前记录规模', children: `${currentEntitySummary.recordCount} 条` },
                    { key: 'detailSource', label: '明细来源', children: currentDetailPreview.sourceLabel || '-' },
                  ]}
                />
              ) : null}
              {previewRows.length ? (
                <Table
                  rowKey="key"
                  columns={previewColumns}
                  dataSource={previewRows}
                  size="small"
                  pagination={false}
                  scroll={{ x: Math.max(previewColumns.length * 180, 1080), y: previewTableScrollY }}
                />
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前对象还没有可展示的明细数据。" />
              )}
            </Space>
          </Drawer>

          <Drawer
            title={selectedField ? `字段说明 · ${selectedField.label}` : '字段说明'}
            open={Boolean(selectedField)}
            width={screens.xl ? 480 : screens.md ? 420 : '100vw'}
            onClose={() => setSelectedFieldContext(null)}
          >
            {selectedField && selectedFieldEntity ? (
              <Space direction="vertical" size={24} className="drawer-body">
                <div className="drawer-section">
                  <Title level={5}>字段摘要</Title>
                  <Descriptions
                    column={1}
                    size="small"
                    items={[
                      { key: 'fieldName', label: '字段名', children: <Text code>{selectedField.fieldName}</Text> },
                      { key: 'label', label: '中文标签', children: selectedField.label },
                      { key: 'dataType', label: '数据类型', children: selectedField.dataType },
                      { key: 'nullable', label: '非空约束', children: selectedField.nullable ? '可空' : '非空' },
                      {
                        key: 'keyType',
                        label: '键约束',
                        children: selectedField.keyType ? selectedField.keyType : '普通字段',
                      },
                      { key: 'entityType', label: '所属对象类型', children: <Tag>{selectedFieldEntity.entityType}</Tag> },
                      { key: 'entityName', label: '主数据类型', children: selectedFieldEntity.fullName },
                    ]}
                  />
                </div>

                <div className="drawer-section">
                  <Title level={5}>字段说明</Title>
                  <Space direction="vertical" size={8}>
                    <Paragraph>{selectedField.description}</Paragraph>
                    <Alert
                      type="info"
                      showIcon
                      message={`来源：${selectedField.source}，样例值：${selectedField.sampleValue ?? '-'}`}
                    />
                    <Space size={[8, 8]} wrap className="field-tag-group">
                      {selectedField.tags.map((tag) => (
                        <Tag key={tag} color={tag === 'required' ? 'red' : tag === 'relation' ? 'processing' : 'gold'}>
                          {tag === 'required' ? '必填字段' : tag === 'relation' ? '关系字段' : '追溯字段'}
                        </Tag>
                      ))}
                    </Space>
                  </Space>
                </div>

                <div className="drawer-section">
                  <Title level={5}>数据库约束</Title>
                  <Space direction="vertical" size={8} className="drawer-list">
                    {getFieldConstraintMessages(selectedField).map((item) => (
                      <Alert key={item} type="warning" showIcon message={item} />
                    ))}
                  </Space>
                </div>

                <div className="drawer-section">
                  <Title level={5}>业务影响</Title>
                  <Space direction="vertical" size={8} className="drawer-list">
                    {getFieldImpactMessages(selectedField).map((item) => (
                      <Alert key={item} type="success" showIcon message={item} />
                    ))}
                  </Space>
                </div>
              </Space>
            ) : (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="点击字段行后，在这里查看真实表结构、样例值和约束信息"
              />
            )}
          </Drawer>
        </>
      ) : null}
    </ConfigProvider>
  );
}

export default App;
