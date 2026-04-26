import { startTransition, useDeferredValue, useEffect, useMemo, useState } from 'react';
import {
  Affix,
  Alert,
  Button,
  Card,
  Descriptions,
  Drawer,
  Empty,
  Grid,
  Input,
  Segmented,
  Space,
  Table,
  Tabs,
  Tag,
  Typography,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import {
  AppstoreOutlined,
  LinkOutlined,
  RadarChartOutlined,
  SafetyCertificateOutlined,
  TableOutlined,
} from '@ant-design/icons';
import { PageContainer } from '@ant-design/pro-components';
import {
  getPointDetail,
  getPointsOverview,
  pointFieldFilterOptions,
  type PointDetailResponse,
  type PointEvidence,
  type PointFieldFilter,
  type PointHistoryRow,
  type PointRecord,
  type PointSampleFieldRow,
  type PointTimeSeriesState,
  type PointTypeDefinition,
  type PointTypeKey,
  type PointsOverviewResponse,
} from '../api/points';

const { Search } = Input;
const { Text, Title, Paragraph } = Typography;

type SelectedPointField = {
  field: PointSampleFieldRow;
  point: PointRecord;
};

function getViewportHeight() {
  return typeof window === 'undefined' ? 900 : window.innerHeight;
}

function getInitialPointType() {
  return (new URLSearchParams(window.location.search).get('pointType') as PointTypeKey | null) ?? 'YC';
}

function getInitialPointId() {
  return new URLSearchParams(window.location.search).get('pointId');
}

function renderPointValue(fieldName: string, value?: string | number | boolean | null) {
  if (value === undefined || value === null || value === '') {
    return <Text type="secondary">-</Text>;
  }

  if (typeof value === 'boolean') {
    return <Tag color={value ? 'success' : 'default'}>{value ? '是' : '否'}</Tag>;
  }

  const lowerFieldName = fieldName.toLowerCase();
  if (lowerFieldName.includes('id') || lowerFieldName.includes('code') || lowerFieldName.includes('field')) {
    return <Text code>{String(value)}</Text>;
  }

  return <Text>{String(value)}</Text>;
}

function emptyState(): PointTimeSeriesState {
  return {
    rawValueCount: 0,
    qualityResultCount: 0,
    lastRawTs: null,
    lastQualityTs: null,
    latestRawBatch: null,
    latestQualityBatch: null,
    rawStatus: '未接入',
    qualityStatus: '暂无',
  };
}

function PointsPage() {
  const screens = Grid.useBreakpoint();
  const [viewportHeight, setViewportHeight] = useState(getViewportHeight);
  const [searchKeyword, setSearchKeyword] = useState('');
  const [selectedType, setSelectedType] = useState<PointTypeKey>(getInitialPointType);
  const [selectedPointId, setSelectedPointId] = useState<string | null>(getInitialPointId);
  const [fieldFilter, setFieldFilter] = useState<PointFieldFilter>('全部字段');
  const [showDetailDrawer, setShowDetailDrawer] = useState(false);
  const [selectedFieldContext, setSelectedFieldContext] = useState<SelectedPointField | null>(null);
  const [overview, setOverview] = useState<PointsOverviewResponse | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(true);
  const [overviewError, setOverviewError] = useState<string | null>(null);
  const [detailMap, setDetailMap] = useState<Record<string, PointDetailResponse>>({});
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
        const payload = await getPointsOverview();
        if (cancelled) {
          return;
        }
        setOverview(payload);
      } catch (error) {
        if (cancelled) {
          return;
        }
        setOverviewError(error instanceof Error ? error.message : '测点概览加载失败。');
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

  const groupedPoints = useMemo(
    () =>
      (overview?.types ?? []).map((type) => ({
        ...type,
        points: (overview?.points ?? []).filter((point) => {
          if (point.pointType !== type.key) {
            return false;
          }
          if (!deferredSearchKeyword) {
            return true;
          }
          return (
            point.listName.toLowerCase().includes(deferredSearchKeyword) ||
            (point.displayName ?? '').toLowerCase().includes(deferredSearchKeyword) ||
            (point.samplePointId ?? '').toLowerCase().includes(deferredSearchKeyword) ||
            (point.rawName ?? '').toLowerCase().includes(deferredSearchKeyword) ||
            point.pointId.toLowerCase().includes(deferredSearchKeyword) ||
            (point.stationDisplayName ?? '').toLowerCase().includes(deferredSearchKeyword) ||
            point.stationCode.toLowerCase().includes(deferredSearchKeyword) ||
            (point.indicatorCode ?? '').toLowerCase().includes(deferredSearchKeyword)
          );
        }),
      })),
    [deferredSearchKeyword, overview],
  );

  useEffect(() => {
    if (!groupedPoints.length) {
      return;
    }

    const selectedGroup = groupedPoints.find((group) => group.key === selectedType);
    if (!selectedGroup) {
      const fallback = groupedPoints.find((group) => group.recordCount > 0) ?? groupedPoints[0];
      startTransition(() => {
        setSelectedType(fallback.key);
        setSelectedPointId(fallback.points[0]?.pointId ?? null);
        setSelectedFieldContext(null);
      });
      return;
    }

    if (!selectedGroup.points.length) {
      if (selectedPointId !== null) {
        setSelectedPointId(null);
      }
      return;
    }

    const pointStillVisible = selectedGroup.points.some((point) => point.pointId === selectedPointId);
    if (!pointStillVisible) {
      startTransition(() => {
        setSelectedPointId(selectedGroup.points[0].pointId);
        setSelectedFieldContext(null);
      });
    }
  }, [groupedPoints, selectedPointId, selectedType]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    params.set('pointType', selectedType);
    if (selectedPointId) {
      params.set('pointId', selectedPointId);
    } else {
      params.delete('pointId');
    }
    const queryString = params.toString();
    const nextUrl = queryString ? `${window.location.pathname}?${queryString}` : window.location.pathname;
    window.history.replaceState({}, '', nextUrl);
  }, [selectedPointId, selectedType]);

  useEffect(() => {
    if (!selectedPointId || detailMap[selectedPointId]) {
      return;
    }

    const pointId = selectedPointId;
    let cancelled = false;

    async function loadDetail() {
      setDetailLoadingMap((current) => ({ ...current, [pointId]: true }));
      setDetailErrorMap((current) => ({ ...current, [pointId]: '' }));

      try {
        const payload = await getPointDetail(pointId);
        if (cancelled) {
          return;
        }
        setDetailMap((current) => ({ ...current, [pointId]: payload }));
      } catch (error) {
        if (cancelled) {
          return;
        }
        setDetailErrorMap((current) => ({
          ...current,
          [pointId]: error instanceof Error ? error.message : '当前测点明细加载失败。',
        }));
      } finally {
        if (!cancelled) {
          setDetailLoadingMap((current) => ({ ...current, [pointId]: false }));
        }
      }
    }

    loadDetail();
    return () => {
      cancelled = true;
    };
  }, [detailMap, selectedPointId]);

  const allVisiblePoints = groupedPoints.flatMap((group) => group.points);
  const selectedTypeMeta =
    groupedPoints.find((item) => item.key === selectedType) ??
    overview?.types.find((item) => item.key === selectedType) ??
    overview?.types[0] ??
    null;
  const selectedPointSummary = overview?.points.find((point) => point.pointId === selectedPointId) ?? null;
  const selectedPointDetail = selectedPointId ? detailMap[selectedPointId] : undefined;
  const selectedPoint = selectedPointDetail?.point ?? selectedPointSummary;
  const selectedPointLoading = Boolean(selectedPointId && detailLoadingMap[selectedPointId]);
  const selectedPointError = selectedPointId ? detailErrorMap[selectedPointId] : '';
  const selectedBusinessOverview = selectedPointDetail?.businessOverview ?? null;
  const selectedRelationDisplay = selectedPointDetail?.relationDisplay ?? null;
  const selectedRealtimeReadiness = selectedPointDetail?.realtimeReadiness ?? null;
  const selectedPointFields = selectedPointDetail?.sampleFieldRows ?? [];
  const selectedPointEvidence = selectedPointDetail?.evidence ?? [];
  const selectedPointIndicator = selectedPointDetail?.indicatorBinding ?? null;
  const selectedPointState = selectedPointDetail?.timeSeriesState ?? emptyState();
  const selectedPointHistorySummary = selectedPointDetail?.historySummary ?? null;
  const selectedPointHistory = selectedPointDetail?.historyRows ?? [];
  const fieldTableScrollY = Math.max(360, Math.floor(viewportHeight * 0.5));
  const detailTableScrollY = Math.max(360, Math.floor(viewportHeight * 0.55));

  const filteredFields = selectedPointFields.filter((field) => {
    if (fieldFilter === '全部字段') {
      return true;
    }
    if (fieldFilter === '关键字段') {
      return field.isKeyField;
    }
    return field.hasValue;
  });

  const fieldColumns: ColumnsType<PointSampleFieldRow> = [
    {
      title: '字段名',
      dataIndex: 'fieldName',
      key: 'fieldName',
      width: 180,
      fixed: 'left',
      render: (value: string) => <Text code>{value}</Text>,
    },
    {
      title: '样例值',
      dataIndex: 'value',
      key: 'value',
      width: 260,
      render: (value?: string | null) => (value ? <Text>{value}</Text> : <Text type="secondary">-</Text>),
    },
    {
      title: '字段角色',
      key: 'isKeyField',
      width: 140,
      render: (_, record) =>
        record.isKeyField ? <Tag color="processing">关键字段</Tag> : <Tag color="default">普通字段</Tag>,
    },
    {
      title: '来源说明',
      dataIndex: 'sourceNote',
      key: 'sourceNote',
    },
    {
      title: '详情',
      key: 'detail',
      width: 100,
      render: (_, record) =>
        selectedPoint ? (
          <Typography.Link
            onClick={(event) => {
              event.stopPropagation();
              setSelectedFieldContext({ field: record, point: selectedPoint });
            }}
          >
            详情
          </Typography.Link>
        ) : null,
    },
  ];

  const evidenceColumns: ColumnsType<PointEvidence> = [
    {
      title: '证据层',
      dataIndex: 'layer',
      key: 'layer',
      width: 120,
      render: (value: string) => <Tag>{value}</Tag>,
    },
    { title: '来源文件', dataIndex: 'sourceFile', key: 'sourceFile', width: 260 },
    { title: '来源 Sheet', dataIndex: 'sourceSheet', key: 'sourceSheet', width: 120 },
    { title: '命中方式', dataIndex: 'matchMethod', key: 'matchMethod', width: 180 },
    { title: '命中字段', dataIndex: 'matchField', key: 'matchField', width: 140 },
    { title: '命中值', dataIndex: 'matchValue', key: 'matchValue', width: 260 },
    {
      title: '结论',
      dataIndex: 'verdict',
      key: 'verdict',
      width: 110,
      render: (value?: string | null) => (value ? <Tag color="success">{value}</Tag> : <Text type="secondary">-</Text>),
    },
    {
      title: '置信度',
      dataIndex: 'confidence',
      key: 'confidence',
      width: 100,
      render: (value?: string | null) => (value ? <Tag color="processing">{value}</Tag> : <Text type="secondary">-</Text>),
    },
    {
      title: '说明',
      dataIndex: 'note',
      key: 'note',
      ellipsis: true,
      render: (value?: string | null) => value || <Text type="secondary">-</Text>,
    },
  ];

  const detailColumns: ColumnsType<PointHistoryRow> = [
    {
      title: '时间',
      dataIndex: 'ts',
      key: 'ts',
      width: 220,
      fixed: 'left',
    },
    {
      title: '测点值',
      dataIndex: 'value',
      key: 'value',
      width: 160,
      render: (value: number | null, record) => renderPointValue(record.histField ?? 'value', value),
    },
    {
      title: '单位',
      dataIndex: 'unit',
      key: 'unit',
      width: 120,
      render: (value?: string | null) => value ?? <Text type="secondary">-</Text>,
    },
    {
      title: '质量标记',
      dataIndex: 'qualityFlag',
      key: 'qualityFlag',
      width: 140,
      render: (value?: string | null) => (value ? <Tag color="processing">{value}</Tag> : <Text type="secondary">-</Text>),
    },
    {
      title: '历史字段',
      dataIndex: 'histField',
      key: 'histField',
      width: 140,
      render: (value?: string | null) => (value ? <Text code>{value}</Text> : <Text type="secondary">-</Text>),
    },
    {
      title: '历史表',
      dataIndex: 'histTable',
      key: 'histTable',
      width: 160,
      render: (value?: string | null) => (value ? <Text code>{value}</Text> : <Text type="secondary">-</Text>),
    },
    {
      title: '数据来源',
      dataIndex: 'dataSource',
      key: 'dataSource',
      width: 140,
      render: (value?: string | null) => value ?? <Text type="secondary">-</Text>,
    },
    {
      title: '批次号',
      dataIndex: 'batchId',
      key: 'batchId',
      width: 220,
      render: (value: string) => <Text code>{value}</Text>,
    },
    {
      title: '入库时间',
      dataIndex: 'createdAt',
      key: 'createdAt',
      width: 220,
      render: (value?: string | null) => value ?? <Text type="secondary">-</Text>,
    },
  ];

  const navigationCard = (
    <Card
      className="master-data-nav-card"
      title={
        <Space>
          <RadarChartOutlined />
          <span>测点目录</span>
        </Space>
      }
      extra={
        <Text type="secondary">
          {allVisiblePoints.length}/{overview?.pageStats.pointCount ?? 0}
        </Text>
      }
      size="small"
      loading={overviewLoading}
    >
      <Search
        placeholder="搜索中文名、CUR 标识、point_id 或场站中文名"
        value={searchKeyword}
        allowClear
        onChange={(event) => setSearchKeyword(event.target.value)}
      />
      <div className="master-data-nav-menu">
        {overviewError ? (
          <Alert type="error" showIcon message={overviewError} />
        ) : groupedPoints.length ? (
          groupedPoints.map((group) => (
            <div key={group.key} className="master-data-nav-section master-data-nav-section-group">
              <div className="master-data-nav-group-title">
                <Text>{group.label}</Text>
                <Text type="secondary">
                  {group.points.length}/{group.recordCount}
                </Text>
              </div>
              {group.points.length ? (
                <div className="master-data-nav-group-list">
                  {group.points.map((point) => (
                    <button
                      key={point.pointId}
                      type="button"
                      className={
                        selectedPointId === point.pointId
                          ? 'master-data-nav-entry master-data-nav-entry-active master-data-nav-entry-nested'
                          : 'master-data-nav-entry master-data-nav-entry-nested'
                      }
                      onClick={() => {
                        startTransition(() => {
                          setSelectedType(group.key);
                          setSelectedPointId(point.pointId);
                          setSelectedFieldContext(null);
                        });
                      }}
                        >
                          <div className="master-data-nav-text">
                        <Text>{point.listName}</Text>
                        <div className="master-data-nav-meta">
                          <Text type="secondary" className="master-data-nav-note">
                            {point.samplePointId ?? point.pointId}
                          </Text>
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              ) : (
                <div className="point-empty-hint">
                  <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description={group.statusNote} />
                </div>
              )}
            </div>
          ))
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前没有可展示的测点目录。" />
        )}
      </div>
    </Card>
  );

  return (
    <>
      <PageContainer
        ghost
        title="测点"
        subTitle="聚焦 TRD-001 相关测点，先看业务信息，再下钻技术映射和历史数据"
        extra={[]}
        content={
          <div className="page-header-content">
            <div className="page-header-description">
              页面聚焦 <Text strong>TRD-001</Text> 相关的 3 个测点。业务展示优先使用
              <Text strong> 测点样例文件中文名称、历史采样保存域名、主数据中文名称 </Text>
              ，桥接和运行映射下沉到技术层查看。
            </div>
            <div className="page-stat-strip">
              <div className="page-stat-item">
                <Text type="secondary" className="page-stat-label">
                  测点类型
                </Text>
                <Text className="page-stat-value">{overview?.pageStats.pointTypes ?? 0} 类</Text>
              </div>
              <div className="page-stat-item">
                <Text type="secondary" className="page-stat-label">
                  已接入测点
                </Text>
                <Text className="page-stat-value">{overview?.pageStats.pointCount ?? 0} 条</Text>
              </div>
              <div className="page-stat-item">
                <Text type="secondary" className="page-stat-label">
                  已确认映射
                </Text>
                <Text className="page-stat-value">{overview?.pageStats.confirmedCount ?? 0} 条</Text>
              </div>
              <div className="page-stat-item">
                <Text type="secondary" className="page-stat-label">
                  证据条数
                </Text>
                <Text className="page-stat-value">{overview?.pageStats.evidenceCount ?? 0} 条</Text>
              </div>
            </div>
            <div className="page-status-strip page-status-strip-success">
              <Space size={12} wrap>
                <Tag color="success">真实数据</Tag>
                <Text strong>
                  {overview?.pageStats.latestBatch ? `最近批次 ${overview.pageStats.latestBatch}` : '当前未返回批次号'}
                </Text>
                <Text type="secondary" className="page-status-note">
                  当前仅展示 `CUR_022 / CUR_037 / CUR_053` 这 3 个测点的历史与加工关联。
                </Text>
              </Space>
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
            <Card title="当前测点概览" className="content-card" loading={selectedPointLoading && !selectedPoint}>
              {selectedPointError ? (
                <Alert type="error" showIcon message={selectedPointError} />
              ) : selectedPoint ? (
                <>
                  <Descriptions
                    column={screens.xl ? 3 : screens.md ? 2 : 1}
                    size="small"
                    styles={{ label: { width: 120 } }}
                    items={[
                      {
                        key: 'pointName',
                        label: '测点名称',
                        children: selectedBusinessOverview?.displayName ? (
                          selectedBusinessOverview.displayName
                        ) : (
                          <Text type="secondary">证据表未提供遥测ID名称</Text>
                        ),
                      },
                      {
                        key: 'samplePointId',
                        label: selectedBusinessOverview?.sampleIdLabel ?? '唯一标识',
                        children: renderPointValue('samplePointId', selectedBusinessOverview?.samplePointId),
                      },
                      { key: 'pointType', label: '测点类型', children: <Tag>{selectedTypeMeta?.label ?? selectedPoint.pointTypeLabel}</Tag> },
                      { key: 'stationName', label: '所属场站', children: selectedBusinessOverview?.stationDisplayName ?? <Text type="secondary">-</Text> },
                      { key: 'indicatorCode', label: '关联指标', children: renderPointValue('indicator_code', selectedBusinessOverview?.indicatorCode) },
                      { key: 'pointRole', label: '测点角色', children: selectedBusinessOverview?.pointRole ?? '-' },
                      { key: 'historyStatus', label: '历史数据', children: selectedBusinessOverview?.historyStatus ?? '-' },
                      { key: 'historyRange', label: '历史范围', children: selectedBusinessOverview?.historyRange ?? <Text type="secondary">暂无历史区间</Text> },
                      { key: 'realtimeReadiness', label: '实时准备态', children: selectedBusinessOverview?.realtimeReadiness ?? '-' },
                      {
                        key: 'pointId',
                        label: '标准测点ID',
                        children: selectedBusinessOverview?.standardPointDisplayId ? (
                          selectedBusinessOverview.standardPointDisplayId
                        ) : (
                          <Text type="secondary">证据表未提供遥测ID名称</Text>
                        ),
                      },
                    ]}
                  />
                  <div className="entity-summary">
                    <Title level={5}>当前说明</Title>
                    <Paragraph>
                      当前选中的是
                      <Text strong> {selectedBusinessOverview?.displayName ?? selectedPoint.samplePointId ?? selectedPoint.pointId}</Text>
                      ，业务首屏优先展示样例口径和主数据中文名称。桥接、CUR 字段映射、实时接口锚点都下沉到“技术映射”查看。
                    </Paragraph>
                    <Alert
                      type="info"
                      showIcon
                      message={`当前类型：${selectedTypeMeta?.label ?? selectedPoint.pointTypeLabel}，${selectedTypeMeta?.summary ?? '当前仅展示 TRD-001 相关测点。'}`}
                    />
                  </div>
                </>
              ) : (
                <Empty
                  image={Empty.PRESENTED_IMAGE_SIMPLE}
                  description={`当前选择的是 ${selectedTypeMeta?.label ?? '该类型'}，这一类暂时没有真实点位。`}
                />
              )}
            </Card>

            <Card
              title="测点字段明细"
              className="content-card content-card-table"
              extra={
                <Space size={12} wrap className="field-card-actions">
                  <Button icon={<TableOutlined />} onClick={() => setShowDetailDrawer(true)} disabled={!selectedPoint}>
                    当前测点明细
                  </Button>
                  <Segmented<PointFieldFilter> value={fieldFilter} options={pointFieldFilterOptions} onChange={setFieldFilter} />
                </Space>
              }
            >
              {selectedPointError ? (
                <Alert type="error" showIcon message={selectedPointError} />
              ) : selectedPoint ? (
                <Table
                  rowKey="key"
                  columns={fieldColumns}
                  dataSource={filteredFields}
                  pagination={false}
                  size="middle"
                  loading={selectedPointLoading && !selectedPointFields.length}
                  scroll={{ x: 1120, y: fieldTableScrollY }}
                  onRow={(record) => ({
                    onClick: () => {
                      setSelectedFieldContext({ field: record, point: selectedPoint });
                    },
                  })}
                  rowClassName={(record) => (selectedFieldContext?.field.key === record.key ? 'field-row field-row-active' : 'field-row')}
                  locale={{ emptyText: '当前测点没有可展示的字段。' }}
                />
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前类型暂无真实点位，字段明细区保持空态。" />
              )}
            </Card>

            <Card title="关联数据" className="content-card">
              {selectedPointError ? (
                <Alert type="error" showIcon message={selectedPointError} />
              ) : selectedPoint ? (
                <Tabs
                  items={[
                    {
                      key: 'relation',
                      label: (
                        <Space size={6}>
                          <LinkOutlined />
                          <span>关联对象</span>
                        </Space>
                      ),
                      children: (
                        <Descriptions
                          bordered
                          size="small"
                          column={screens.md ? 2 : 1}
                          items={[
                            { key: 'stationDisplayName', label: '场站名称', children: selectedRelationDisplay?.stationDisplayName ?? <Text type="secondary">-</Text> },
                            { key: 'dispatchDisplayName', label: '调度单元名称', children: selectedRelationDisplay?.dispatchDisplayName ?? <Text type="secondary">-</Text> },
                            { key: 'tradingDisplayName', label: '交易单元名称', children: selectedRelationDisplay?.tradingDisplayName ?? <Text type="secondary">-</Text> },
                            { key: 'objectTypeLabel', label: '主数据对象类型', children: selectedRelationDisplay?.objectTypeLabel ?? <Text type="secondary">-</Text> },
                          ]}
                        />
                      ),
                    },
                    {
                      key: 'evidence',
                      label: (
                        <Space size={6}>
                          <SafetyCertificateOutlined />
                          <span>证据链</span>
                        </Space>
                      ),
                      children: selectedPointEvidence.length ? (
                        <Table
                          rowKey={(record) => `${record.pointId}-${record.layer}-${record.matchField ?? 'none'}`}
                          columns={evidenceColumns}
                          dataSource={selectedPointEvidence}
                          size="small"
                          pagination={false}
                          scroll={{ x: 1320 }}
                        />
                      ) : (
                        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前测点还没有证据链样例。" />
                      ),
                    },
                    {
                      key: 'indicator',
                      label: '指标关系',
                      children: selectedPointIndicator ? (
                        <Descriptions
                          bordered
                          size="small"
                          column={1}
                          items={[
                            { key: 'indicatorCode', label: '指标编码', children: renderPointValue('indicator_code', selectedPointIndicator.indicatorCode) },
                            { key: 'indicatorName', label: '指标名称', children: selectedPointIndicator.indicatorName },
                            { key: 'indicatorCategory', label: '指标类别', children: selectedPointIndicator.indicatorCategory ?? '-' },
                            { key: 'unit', label: '指标单位', children: selectedPointIndicator.unit ?? '-' },
                            { key: 'sampleFreq', label: '采样频率', children: selectedPointIndicator.sampleFreq ?? '-' },
                            {
                              key: 'status',
                              label: '当前状态',
                              children: <Tag color={selectedPointIndicator.status === 'ACTIVE' ? 'success' : 'default'}>{selectedPointIndicator.status ?? '-'}</Tag>,
                            },
                            { key: 'bindingCount', label: '绑定记录数', children: `${selectedPointIndicator.bindingCount} 条` },
                            { key: 'formulaDesc', label: '公式说明', children: selectedPointIndicator.formulaDesc ?? '-' },
                          ]}
                        />
                      ) : (
                        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前测点还没有关联指标说明。" />
                      ),
                    },
                    {
                      key: 'history',
                      label: '历史数据概况',
                      children: (
                        <>
                          <div className="point-state-grid">
                            <div className="page-stat-item">
                              <Text type="secondary" className="page-stat-label">
                                历史数据状态
                              </Text>
                              <Text className="page-stat-value point-state-value">{selectedPointState.rawStatus}</Text>
                            </div>
                            <div className="page-stat-item">
                              <Text type="secondary" className="page-stat-label">
                                历史行数
                              </Text>
                              <Text className="page-stat-value point-state-value">{selectedPointHistorySummary?.rowCount ?? 0}</Text>
                            </div>
                            <div className="page-stat-item">
                              <Text type="secondary" className="page-stat-label">
                                最近原始值时间
                              </Text>
                              <Text className="page-stat-value point-state-value">{selectedPointHistorySummary?.latestTs ?? '-'}</Text>
                            </div>
                            <div className="page-stat-item">
                              <Text type="secondary" className="page-stat-label">
                                最近批次
                              </Text>
                              <Text className="page-stat-value point-state-value">
                                {selectedPointState.latestRawBatch ?? selectedPointState.latestQualityBatch ?? '-'}
                              </Text>
                            </div>
                          </div>
                          <div className="entity-summary">
                            <Alert
                              type="info"
                              showIcon
                              message={`当前点位 RAW ${selectedPointState.rawValueCount} 条，最新值 ${selectedPointHistorySummary?.latestValue ?? '-'} ${selectedPointHistorySummary?.latestUnit ?? ''}`.trim()}
                            />
                          </div>
                        </>
                      ),
                    },
                    {
                      key: 'realtime',
                      label: '实时准备态',
                      children: (
                        <Descriptions
                          bordered
                          size="small"
                          column={screens.md ? 2 : 1}
                          items={[
                            { key: 'statusLabel', label: '准备状态', children: selectedRealtimeReadiness?.statusLabel ?? '-' },
                            {
                              key: 'mappingStatus',
                              label: '映射状态',
                              children: selectedRealtimeReadiness?.mappingStatus ? (
                                <Tag color={selectedRealtimeReadiness.mappingStatus === 'CONFIRMED' ? 'success' : 'warning'}>
                                  {selectedRealtimeReadiness.mappingStatus}
                                </Tag>
                              ) : (
                                <Text type="secondary">-</Text>
                              ),
                            },
                            { key: 'qualityStatus', label: '质检状态', children: selectedRealtimeReadiness?.qualityStatus ?? '-' },
                            { key: 'lastQualityTs', label: '最近质检时间', children: selectedRealtimeReadiness?.lastQualityTs ?? <Text type="secondary">暂无</Text> },
                          ]}
                        />
                      ),
                    },
                  ]}
                />
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前类型暂时没有可展示的关联数据。" />
              )}
            </Card>
          </div>
        </div>
      </PageContainer>

      <Drawer
        title={selectedPoint ? `${selectedPoint.displayName ?? selectedPoint.samplePointId ?? selectedPoint.pointId}历史明细` : '当前测点历史明细'}
        open={showDetailDrawer}
        width={screens.xxl ? 1320 : screens.xl ? 1180 : screens.lg ? 980 : '100vw'}
        onClose={() => setShowDetailDrawer(false)}
      >
        {selectedPointError ? (
          <Alert type="error" showIcon message={selectedPointError} />
        ) : selectedPoint ? (
          <Space direction="vertical" size={16} className="drawer-body">
            <Alert
              type="info"
              showIcon
              message={`当前展示的是 ${selectedPoint.displayName ?? selectedPoint.samplePointId ?? selectedPoint.pointId} 在 ts_raw_value 里的历史明细；样例来源对应“测点-交易有功功率查询结果导出.xlsx”，如果库表还没导入历史值，这里保持空态。`}
            />
            <Descriptions
              bordered
              size="small"
              column={screens.lg ? 4 : 2}
              items={[
                { key: 'pointType', label: '测点类型', children: <Tag>{selectedTypeMeta?.label ?? selectedPoint.pointTypeLabel}</Tag> },
                { key: 'samplePointId', label: selectedPoint.sampleIdLabel ?? '唯一标识', children: renderPointValue('samplePointId', selectedPoint.samplePointId) },
                { key: 'pointId', label: '标准测点ID', children: renderPointValue('point_id', selectedPoint.pointId) },
                { key: 'stationName', label: '所属场站', children: selectedPoint.stationDisplayName ?? <Text type="secondary">-</Text> },
                { key: 'indicatorCode', label: '指标编码', children: renderPointValue('indicator_code', selectedPoint.indicatorCode) },
                { key: 'histField', label: '历史字段', children: renderPointValue('hist_field', selectedPoint.histField) },
                { key: 'historyRows', label: '历史行数', children: `${selectedPointHistory.length} 条` },
              ]}
            />
            {selectedPointHistory.length ? (
              <Table
                rowKey="id"
                columns={detailColumns}
                dataSource={selectedPointHistory}
                size="small"
                loading={selectedPointLoading && !selectedPointHistory.length}
                pagination={{ pageSize: 50, showSizeChanger: false }}
                scroll={{ x: 1360, y: detailTableScrollY }}
              />
            ) : (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前测点还没有导入历史明细数据。" />
            )}
          </Space>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前类型还没有可展开的点位明细。" />
        )}
      </Drawer>

      <Drawer
        title={selectedFieldContext ? `字段说明 · ${selectedFieldContext.field.label}` : '字段说明'}
        open={Boolean(selectedFieldContext)}
        width={screens.xl ? 480 : screens.md ? 420 : '100vw'}
        onClose={() => setSelectedFieldContext(null)}
      >
        {selectedFieldContext ? (
          <Space direction="vertical" size={24} className="drawer-body">
            <div className="drawer-section">
              <Title level={5}>字段摘要</Title>
              <Descriptions
                column={1}
                size="small"
                items={[
                  { key: 'fieldName', label: '字段名', children: <Text code>{selectedFieldContext.field.fieldName}</Text> },
                  { key: 'label', label: '展示标签', children: selectedFieldContext.field.label },
                  { key: 'sampleFileName', label: '样例文件', children: selectedFieldContext.field.sampleFileName },
                  {
                    key: 'pointName',
                    label: '所属测点',
                    children: selectedFieldContext.point.displayName ?? selectedFieldContext.point.samplePointId ?? selectedFieldContext.point.pointId,
                  },
                  { key: 'pointType', label: '测点类型', children: <Tag>{selectedTypeMeta?.label ?? selectedFieldContext.point.pointTypeLabel}</Tag> },
                ]}
              />
            </div>

            <div className="drawer-section">
              <Title level={5}>字段说明</Title>
              <Space direction="vertical" size={8}>
                <Paragraph>{selectedFieldContext.field.sourceNote}</Paragraph>
                <Alert
                  type="info"
                  showIcon
                  message={`当前值：${selectedFieldContext.field.value ?? '-'}，${selectedFieldContext.field.isKeyField ? '这是关键字段。' : '这是普通字段。'}`}
                />
              </Space>
            </div>

            <div className="drawer-section">
              <Title level={5}>展示规则</Title>
              <Space direction="vertical" size={8} className="drawer-list">
                <Alert
                  type={selectedFieldContext.field.sampleMatched ? 'success' : 'warning'}
                  showIcon
                  message={
                    selectedFieldContext.field.sampleMatched
                      ? '当前测点已经匹配到样例行，字段值直接来自样例文件。'
                      : '当前测点没有匹配到样例行，所以这里展示的是样例字段骨架。'
                  }
                />
              </Space>
            </div>
          </Space>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="点击字段行后，在这里查看字段说明和业务影响。" />
        )}
      </Drawer>
    </>
  );
}

export default PointsPage;
