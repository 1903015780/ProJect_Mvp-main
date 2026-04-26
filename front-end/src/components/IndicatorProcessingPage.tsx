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
} from '@ant-design/icons';
import { PageContainer } from '@ant-design/pro-components';
import {
  getIndicatorExecutionDetail,
  getIndicatorDetail,
  getIndicatorsOverview,
  runIndicatorDemo,
  type IndicatorBindingRow,
  type IndicatorExecutionDetailResponse,
  type IndicatorDemoRunResponse,
  type IndicatorDetailResponse,
  type IndicatorExecutionRecord,
  type IndicatorLineageRow,
  type IndicatorResultRow,
  type IndicatorsOverviewResponse,
  type IndicatorListItem,
  type LineageGraphNode,
} from '../api/indicators';

const { Search } = Input;
const { Text } = Typography;

const DEFAULT_INDICATOR_CODE = 'JS-DG-TRD-001';
const DERIVED_INDICATOR_CODE = 'JS-DG-TRD-001-H1';

function getViewportHeight() {
  return typeof window === 'undefined' ? 900 : window.innerHeight;
}

function getInitialIndicatorCode() {
  return new URLSearchParams(window.location.search).get('indicatorCode') ?? DEFAULT_INDICATOR_CODE;
}

function renderValue(value?: string | number | boolean | null) {
  if (value === undefined || value === null || value === '') {
    return <Text type="secondary">-</Text>;
  }
  if (typeof value === 'boolean') {
    return value ? '是' : '否';
  }
  return String(value);
}

function renderCode(value?: string | number | boolean | null) {
  if (value === undefined || value === null || value === '') {
    return <Text type="secondary">-</Text>;
  }
  return <Text code>{String(value)}</Text>;
}

function renderStatusTag(status?: string | null) {
  if (!status) {
    return <Tag>未知</Tag>;
  }

  if (status === 'SUCCESS' || status === 'ACTIVE' || status === 'ready') {
    return <Tag color="success">{status}</Tag>;
  }

  if (status === 'FAILED' || status === 'error') {
    return <Tag color="error">{status}</Tag>;
  }

  if (status === 'RUNNING') {
    return <Tag color="processing">RUNNING</Tag>;
  }

  if (status === 'empty' || status === '待注册') {
    return <Tag>待就绪</Tag>;
  }

  return <Tag color="default">{status}</Tag>;
}

function formatStatValue(value: number, suffix = '') {
  return `${value}${suffix}`;
}

function objectEntries(meta: Record<string, unknown>) {
  return Object.entries(meta).filter(([, value]) => {
    if (value === undefined || value === null || value === '') {
      return false;
    }
    return typeof value !== 'object';
  });
}

function buildDerivedLineageFlow(detail: IndicatorDetailResponse) {
  const sourceFields = detail.lineageView?.sourceFields ?? [];
  const stationResults = detail.stationHourlyResults ?? [];
  const totalResult = detail.totalHourlyResult ?? null;
  const sampleRows = detail.lineageView?.sampleRows ?? [];
  const upstreamCountByStation = new Map<string, number>();

  sampleRows.forEach((row) => {
    if (row.scopeType === 'station' && row.stationCode) {
      upstreamCountByStation.set(row.stationCode, (upstreamCountByStation.get(row.stationCode) ?? 0) + 1);
    }
  });

  const columns = [
    {
      id: 'upstream',
      title: '上游结果窗口',
      nodes: [
        {
          id: 'upstream-window',
          label: 'TRD-001 5分钟结果',
          type: 'indicator' as const,
          status: 'ready',
          meta: {
            indicatorCode: DEFAULT_INDICATOR_CODE,
            window: detail.windowInfo?.label ?? '-',
            rowCount: detail.lineageView?.summary.sourceRowCount ?? 0,
            unit: 'kW',
            latestBatchId: detail.lineageView?.summary.latestBatchId ?? null,
          },
        },
      ],
    },
    {
      id: 'binding',
      title: '场站绑定',
      nodes: sourceFields.map((binding) => ({
        id: `binding-${binding.bindingId}`,
        label: binding.stationDisplayName ?? binding.scopeDisplayName ?? binding.scopeKey,
        type: 'binding' as const,
        status: binding.mappingStatus ?? 'ready',
        meta: {
          stationCode: binding.stationCode,
          pointUniqueId: binding.pointUniqueId,
          pointId: binding.pointId,
          sourceIndicatorCode: binding.sourceIndicatorCode,
          transformExpr: binding.convertExpr,
          upstreamRows: upstreamCountByStation.get(binding.stationCode) ?? 0,
        },
      })),
    },
    {
      id: 'station-results',
      title: '场站小时均值',
      nodes: stationResults.map((result) => ({
        id: `station-${result.scopeKey}`,
        label: result.stationDisplayName ?? result.scopeDisplayName ?? result.scopeKey,
        type: 'result' as const,
        status: result.resultStatus ?? 'ready',
        meta: {
          stationCode: result.stationCode,
          resultId: result.resultId,
          value: result.value,
          unit: result.unit,
          ts: result.ts,
          batchId: result.batchId,
        },
      })),
    },
    {
      id: 'aggregation',
      title: '汇总换算',
      nodes: [
        {
          id: 'aggregation-node',
          label: '三场站求和 /1000',
          type: 'formula' as const,
          status: 'ready',
          meta: {
            transformExpr: 'SUM_THEN_DIVIDE_BY_1000',
            inputUnit: 'kW',
            outputUnit: 'MW',
            stationCount: stationResults.length,
          },
        },
      ],
    },
    {
      id: 'output',
      title: '结果产出',
      nodes: totalResult
        ? [
            {
              id: 'total-result',
              label: totalResult.scopeDisplayName ?? '三场站汇总',
              type: 'result' as const,
              status: totalResult.resultStatus ?? 'ready',
              meta: {
                resultId: totalResult.resultId,
                scopeKey: totalResult.scopeKey,
                value: totalResult.value,
                unit: totalResult.unit,
                ts: totalResult.ts,
                batchId: totalResult.batchId,
              },
            },
          ]
        : [],
    },
  ];

  const edges = [
    ...sourceFields.map((binding) => ({
      source: 'upstream-window',
      target: `binding-${binding.bindingId}`,
      label: `${upstreamCountByStation.get(binding.stationCode) ?? 0} 条窗口结果`,
    })),
    ...stationResults.map((result) => ({
      source: `binding-${sourceFields.find((binding) => binding.stationCode === result.stationCode)?.bindingId ?? result.scopeKey}`,
      target: `station-${result.scopeKey}`,
      label: 'AVG_1H',
    })),
    ...stationResults.map((result) => ({
      source: `station-${result.scopeKey}`,
      target: 'aggregation-node',
      label: '参与求和',
    })),
    ...(totalResult
      ? [
          {
            source: 'aggregation-node',
            target: 'total-result',
            label: '÷1000 输出 MW',
          },
        ]
      : []),
  ];

  return { columns, edges };
}

function renderStationResultSummary(record: IndicatorResultRow) {
  return (
    <Space direction="vertical" size={0}>
      <Text>{record.stationDisplayName ?? record.scopeDisplayName ?? record.scopeKey}</Text>
      <Text type="secondary">{record.stationCode ?? record.scopeKey}</Text>
    </Space>
  );
}

function IndicatorProcessingPage() {
  const screens = Grid.useBreakpoint();
  const [viewportHeight, setViewportHeight] = useState(getViewportHeight);
  const [searchKeyword, setSearchKeyword] = useState('');
  const [selectedIndicatorCode, setSelectedIndicatorCode] = useState(getInitialIndicatorCode);
  const [overview, setOverview] = useState<IndicatorsOverviewResponse | null>(null);
  const [detail, setDetail] = useState<IndicatorDetailResponse | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [overviewError, setOverviewError] = useState<string | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [runningDemo, setRunningDemo] = useState(false);
  const [runFeedback, setRunFeedback] = useState<IndicatorDemoRunResponse | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [refreshToken, setRefreshToken] = useState(0);
  const [selectedGraphNode, setSelectedGraphNode] = useState<LineageGraphNode | null>(null);
  const [selectedExecutionBatchId, setSelectedExecutionBatchId] = useState<string | null>(null);
  const [executionDetail, setExecutionDetail] = useState<IndicatorExecutionDetailResponse | null>(null);
  const [executionDetailLoading, setExecutionDetailLoading] = useState(false);
  const [executionDetailError, setExecutionDetailError] = useState<string | null>(null);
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
        const payload = await getIndicatorsOverview();
        if (cancelled) {
          return;
        }
        setOverview(payload);
      } catch (error) {
        if (!cancelled) {
          setOverviewError(error instanceof Error ? error.message : '指标概览加载失败。');
        }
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
  }, [refreshToken]);

  const filteredItems = useMemo(
    () =>
      (overview?.items ?? []).filter((item) => {
        if (!deferredSearchKeyword) {
          return true;
        }
        return (
          item.indicatorCode.toLowerCase().includes(deferredSearchKeyword) ||
          item.indicatorName.toLowerCase().includes(deferredSearchKeyword) ||
          (item.businessDomain ?? '').toLowerCase().includes(deferredSearchKeyword)
        );
      }),
    [deferredSearchKeyword, overview],
  );

  useEffect(() => {
    if (!filteredItems.length) {
      return;
    }

    const itemStillVisible = filteredItems.some((item) => item.indicatorCode === selectedIndicatorCode);
    if (!itemStillVisible) {
      startTransition(() => {
        setSelectedIndicatorCode(filteredItems[0].indicatorCode);
      });
    }
  }, [filteredItems, selectedIndicatorCode]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    params.set('indicatorCode', selectedIndicatorCode);
    const queryString = params.toString();
    const nextUrl = queryString ? `${window.location.pathname}?${queryString}` : window.location.pathname;
    window.history.replaceState({}, '', nextUrl);
  }, [selectedIndicatorCode]);

  useEffect(() => {
    let cancelled = false;

    async function loadDetail() {
      setDetailLoading(true);
      setDetailError(null);

      try {
        const payload = await getIndicatorDetail(selectedIndicatorCode);
        if (cancelled) {
          return;
        }
        setDetail(payload);
      } catch (error) {
        if (!cancelled) {
          setDetailError(error instanceof Error ? error.message : '指标详情加载失败。');
        }
      } finally {
        if (!cancelled) {
          setDetailLoading(false);
        }
      }
    }

    loadDetail();
    return () => {
      cancelled = true;
    };
  }, [refreshToken, selectedIndicatorCode]);

  useEffect(() => {
    if (!selectedExecutionBatchId) {
      setExecutionDetail(null);
      setExecutionDetailError(null);
      return;
    }
    const batchId = selectedExecutionBatchId;

    let cancelled = false;

    async function loadExecutionDetail() {
      setExecutionDetailLoading(true);
      setExecutionDetailError(null);

      try {
        const payload = await getIndicatorExecutionDetail(selectedIndicatorCode, batchId);
        if (cancelled) {
          return;
        }
        setExecutionDetail(payload);
      } catch (error) {
        if (!cancelled) {
          setExecutionDetailError(error instanceof Error ? error.message : '批次详情加载失败。');
        }
      } finally {
        if (!cancelled) {
          setExecutionDetailLoading(false);
        }
      }
    }

    loadExecutionDetail();
    return () => {
      cancelled = true;
    };
  }, [selectedExecutionBatchId, selectedIndicatorCode]);

  const latestBatchSummary = detail?.latestBatchSummary ?? null;
  const lineGraphColumns = detail?.lineageGraph.columns ?? [];
  const isDerivedIndicator = detail?.viewMode === 'derived_h1';
  const derivedLineageFlow = useMemo(
    () => (detail?.viewMode === 'derived_h1' ? buildDerivedLineageFlow(detail) : null),
    [detail],
  );
  const selectedListItem =
    overview?.items.find((item) => item.indicatorCode === selectedIndicatorCode) ?? filteredItems[0] ?? null;
  const resultTableScrollY = Math.max(320, Math.floor(viewportHeight * 0.42));
  const executionScrollY = Math.max(240, Math.floor(viewportHeight * 0.3));
  const indicatorDisplayName = detail?.basicInfo.indicatorName ?? selectedListItem?.indicatorName ?? '指标样例';
  const indicatorDisplayCode = detail?.basicInfo.indicatorCode ?? selectedIndicatorCode;
  const derivedWindowLabel =
    detail?.windowInfo?.label ??
    (detail?.windowInfo ? `${detail.windowInfo.windowStart} - ${detail.windowInfo.windowEnd}` : null);
  const runButtonLabel = isDerivedIndicator ? '运行 1 小时派生演示批次' : '运行 TRD-001 演示批次';
  const executionEmptyText = isDerivedIndicator
    ? '还没有执行过 1 小时派生演示批次。'
    : '还没有执行过 TRD-001 演示批次。';

  const summaryStats = [
    { key: 'indicatorCount', label: '样例指标', value: formatStatValue(detail?.pageStats.indicatorCount ?? 0, ' 个') },
    { key: 'bindingCount', label: '已绑定测点', value: formatStatValue(detail?.pageStats.bindingCount ?? 0, ' 个') },
    { key: 'latestBatch', label: '最近批次', value: detail?.pageStats.latestBatch ?? '尚未执行' },
    { key: 'resultCount', label: '结果条数', value: formatStatValue(detail?.pageStats.resultCount ?? 0, ' 条') },
    { key: 'lineageCount', label: '血缘条数', value: formatStatValue(detail?.pageStats.lineageCount ?? 0, ' 条') },
  ];

  const indicatorColumns: ColumnsType<IndicatorListItem> = [
    {
      title: '指标',
      key: 'indicator',
      render: (_, record) => (
        <Space direction="vertical" size={0}>
          <Text strong>{record.indicatorName}</Text>
          <Text type="secondary">{record.indicatorCode}</Text>
        </Space>
      ),
    },
    {
      title: '状态',
      dataIndex: 'displayStatus',
      key: 'displayStatus',
      width: 140,
      render: (value: string) => <Tag color={value === '已产出结果' ? 'success' : value === '最近批次失败' ? 'error' : 'default'}>{value}</Tag>,
    },
  ];

  const bindingColumns: ColumnsType<IndicatorBindingRow> = [
    {
      title: '场站',
      key: 'station',
      width: 220,
      render: (_, record) => (
        <Space direction="vertical" size={0}>
          <Text>{record.stationDisplayName ?? record.scopeDisplayName ?? record.scopeKey}</Text>
          <Text type="secondary">{record.stationCode}</Text>
        </Space>
      ),
    },
    {
      title: '测点',
      key: 'point',
      width: 220,
      render: (_, record) => (
        <Space direction="vertical" size={0}>
          <Text>{record.pointUniqueId ?? record.pointLabel ?? record.scopeDisplayName ?? record.scopeKey}</Text>
          <Text type="secondary">{record.pointId ?? record.sourceIndicatorCode ?? '-'}</Text>
        </Space>
      ),
    },
    {
      title: '唯一标识',
      dataIndex: 'pointUniqueId',
      key: 'pointUniqueId',
      width: 140,
      render: renderCode,
    },
    {
      title: '历史字段',
      dataIndex: 'histField',
      key: 'histField',
      width: 160,
      render: renderCode,
    },
    {
      title: '转换',
      dataIndex: 'convertExpr',
      key: 'convertExpr',
      width: 180,
    },
    {
      title: '状态',
      dataIndex: 'mappingStatus',
      key: 'mappingStatus',
      width: 120,
      render: renderStatusTag,
    },
  ];

  const executionColumns: ColumnsType<IndicatorExecutionRecord> = [
    { title: '批次号', dataIndex: 'batchId', key: 'batchId', width: 220, render: renderCode },
    { title: '任务', dataIndex: 'taskLabel', key: 'taskLabel', width: 160, render: renderValue },
    { title: '状态', dataIndex: 'status', key: 'status', width: 120, render: renderStatusTag },
    { title: '开始时间', dataIndex: 'startedAt', key: 'startedAt', width: 180, render: renderValue },
    { title: '结束时间', dataIndex: 'finishedAt', key: 'finishedAt', width: 180, render: renderValue },
    { title: 'OK', dataIndex: 'okCount', key: 'okCount', width: 90, render: renderValue },
    { title: 'ERR', dataIndex: 'errCount', key: 'errCount', width: 90, render: renderValue },
    { title: '说明', dataIndex: 'note', key: 'note', ellipsis: true },
    {
      title: '详情',
      key: 'actions',
      width: 100,
      fixed: 'right',
      render: (_, record) => (
        <Button type="link" size="small" onClick={() => setSelectedExecutionBatchId(record.batchId)}>
          详情
        </Button>
      ),
    },
  ];

  const resultColumns: ColumnsType<IndicatorResultRow> = [
    { title: '时间', dataIndex: 'ts', key: 'ts', width: 180, render: renderValue },
    {
      title: '场站',
      key: 'station',
      width: 220,
      render: (_, record) => (
        <Space direction="vertical" size={0}>
          <Text>{record.stationDisplayName ?? record.scopeDisplayName ?? record.scopeKey}</Text>
          <Text type="secondary">{record.stationCode}</Text>
        </Space>
      ),
    },
    { title: 'scope', dataIndex: 'scopeKey', key: 'scopeKey', width: 140, render: renderCode },
    { title: '值', dataIndex: 'value', key: 'value', width: 120, render: renderValue },
    { title: '单位', dataIndex: 'unit', key: 'unit', width: 100, render: renderValue },
    { title: '状态', dataIndex: 'resultStatus', key: 'resultStatus', width: 120, render: renderStatusTag },
    { title: '批次', dataIndex: 'batchId', key: 'batchId', width: 220, render: renderCode },
    { title: '质量摘要', dataIndex: 'qualitySummary', key: 'qualitySummary', ellipsis: true },
  ];

  const lineageColumns: ColumnsType<IndicatorLineageRow> = [
    {
      title: '来源场站',
      key: 'station',
      width: 220,
      render: (_, record) => (
        <Space direction="vertical" size={0}>
          <Text>{record.stationDisplayName ?? record.stationCode}</Text>
          <Text type="secondary">{record.stationCode}</Text>
        </Space>
      ),
    },
    {
      title: '来源测点',
      key: 'sourcePoint',
      width: 240,
      render: (_, record) => (
        <Space direction="vertical" size={0}>
          <Text>{record.sourcePointUniqueId ?? record.sourcePointLabel}</Text>
          <Text type="secondary">{record.sourcePointId}</Text>
        </Space>
      ),
    },
    { title: '来源时间', dataIndex: 'sourceTs', key: 'sourceTs', width: 180, render: renderValue },
    { title: '来源值', dataIndex: 'sourceValue', key: 'sourceValue', width: 120, render: renderValue },
    { title: '标准值', dataIndex: 'normalizedValue', key: 'normalizedValue', width: 120, render: renderValue },
    { title: '角色', dataIndex: 'role', key: 'role', width: 120, render: renderValue },
    { title: '结果值', dataIndex: 'resultValue', key: 'resultValue', width: 120, render: renderValue },
    { title: '来源批次', dataIndex: 'sourceBatchId', key: 'sourceBatchId', width: 220, render: renderCode },
    {
      title: '公式片段',
      dataIndex: 'appliedFormulaFragment',
      key: 'appliedFormulaFragment',
      ellipsis: true,
    },
  ];

  const derivedLineageColumns: ColumnsType<IndicatorLineageRow> = [
    {
      title: '结果层级',
      key: 'resultLayer',
      width: 180,
      render: (_, record) => (
        <Space direction="vertical" size={0}>
          <Text>{record.scopeType === 'portfolio_total' ? '三场站总结果' : '场站小时结果'}</Text>
          <Text type="secondary">{record.stationDisplayName ?? record.stationCode}</Text>
        </Space>
      ),
    },
    { title: '来源指标', dataIndex: 'sourceIndicatorCode', key: 'sourceIndicatorCode', width: 160, render: renderCode },
    { title: '来源结果', dataIndex: 'sourceResultId', key: 'sourceResultId', width: 220, render: renderCode },
    { title: '来源时间', dataIndex: 'sourceTs', key: 'sourceTs', width: 180, render: renderValue },
    { title: '来源值', dataIndex: 'sourceValue', key: 'sourceValue', width: 120, render: renderValue },
    { title: '来源单位', dataIndex: 'sourceUnit', key: 'sourceUnit', width: 100, render: renderValue },
    { title: '转换规则', dataIndex: 'transformExpr', key: 'transformExpr', width: 220, render: renderValue },
    { title: '归一值', dataIndex: 'normalizedValue', key: 'normalizedValue', width: 120, render: renderValue },
    { title: '结果值', dataIndex: 'resultValue', key: 'resultValue', width: 120, render: renderValue },
    { title: '结果单位', dataIndex: 'resultUnit', key: 'resultUnit', width: 100, render: renderValue },
  ];

  const derivedStationColumns: ColumnsType<IndicatorResultRow> = [
    {
      title: '场站',
      key: 'station',
      width: 220,
      render: (_, record) => renderStationResultSummary(record),
    },
    { title: '时间窗口起点', dataIndex: 'ts', key: 'ts', width: 180, render: renderValue },
    { title: '平均值', dataIndex: 'value', key: 'value', width: 140, render: renderValue },
    { title: '单位', dataIndex: 'unit', key: 'unit', width: 100, render: renderValue },
    { title: '状态', dataIndex: 'resultStatus', key: 'resultStatus', width: 120, render: renderStatusTag },
    { title: '批次', dataIndex: 'batchId', key: 'batchId', width: 220, render: renderCode },
  ];

  async function handleRunDemo() {
    setRunningDemo(true);
    setRunError(null);

    try {
      const payload = await runIndicatorDemo(selectedIndicatorCode);
      setRunFeedback(payload);
      setRefreshToken((current) => current + 1);
    } catch (error) {
      setRunError(error instanceof Error ? error.message : '演示批次执行失败。');
    } finally {
      setRunningDemo(false);
    }
  }

  const navigationCard = (
    <Card
      className="indicator-nav-card"
      title={
        <Space>
          <AppstoreOutlined />
          <span>指标列表</span>
        </Space>
      }
      size="small"
      loading={overviewLoading}
    >
      <Search
        placeholder="搜索指标编码、名称或业务领域"
        value={searchKeyword}
        allowClear
        onChange={(event) => setSearchKeyword(event.target.value)}
      />
      <div className="indicator-nav-menu">
        {overviewError ? (
          <Alert type="error" showIcon message={overviewError} />
        ) : filteredItems.length ? (
          <Table
            rowKey="indicatorCode"
            columns={indicatorColumns}
            dataSource={filteredItems}
            size="small"
            pagination={false}
            showHeader={false}
            rowClassName={(record) =>
              record.indicatorCode === selectedIndicatorCode
                ? 'indicator-nav-row indicator-nav-row-active'
                : 'indicator-nav-row'
            }
            onRow={(record) => ({
              onClick: () => {
                startTransition(() => {
                  setSelectedIndicatorCode(record.indicatorCode);
                  setRunFeedback(null);
                  setRunError(null);
                  setSelectedExecutionBatchId(null);
                });
              },
            })}
          />
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前没有可展示的指标样例。" />
        )}
      </div>
    </Card>
  );

  return (
    <PageContainer
      ghost
      title="指标加工"
      subTitle={isDerivedIndicator ? '围绕固定 1 小时窗口展示派生指标的组织汇总、结果与血缘' : '围绕 TRD-001 展示指标定义、执行记录、结果与血缘关系'}
      content={
        <div className="page-header-content">
          <div className="page-header-description">
            当前选中
            <Text strong>{` ${indicatorDisplayCode} / ${indicatorDisplayName} `}</Text>
            ，页面直接读取
            <Text strong> cfg_indicator / cfg_indicator_binding / ts_indicator_result / ts_indicator_lineage / log_batch </Text>
            {isDerivedIndicator ? '，并基于 TRD-001 的 5 分钟结果展示固定 1 小时派生样例。' : '，并可从页面触发一次演示批次。'}
          </div>
          {isDerivedIndicator && detail?.windowInfo ? (
            <div className="page-status-strip">
              <Space size={12} wrap>
                <Text strong>固定窗口</Text>
                <Text>{detail.windowInfo.windowStart}</Text>
                <Text type="secondary">至</Text>
                <Text>{detail.windowInfo.windowEnd}</Text>
              </Space>
            </div>
          ) : null}
          <div className="page-stat-strip indicator-stat-strip">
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
              detail?.pageStats.latestBatchStatus === 'SUCCESS' ? 'page-status-strip page-status-strip-success' : 'page-status-strip'
            }
          >
            <Space size={12} wrap>
              {renderStatusTag(detail?.pageStats.latestBatchStatus ?? '待执行')}
              <Text strong>
                {detail?.pageStats.latestBatch
                  ? `最近批次 ${detail.pageStats.latestBatch}`
                  : '当前还没有成功的指标加工样例批次。'}
              </Text>
              <Text type="secondary" className="page-status-note">
                {detail?.emptyStateReason
                  ? `${detail.emptyStateReason}。可以直接点击“${runButtonLabel}”装载绑定、结果和血缘。`
                  : isDerivedIndicator
                    ? '派生结果来自 TRD-001 5 分钟结果的固定 1 小时窗口计算，血缘记录为结果到结果的映射。'
                    : '数据流、执行记录、结果和血缘都来自真实 DuckDB 账表。'}
              </Text>
            </Space>
          </div>
        </div>
      }
    >
      {!screens.lg ? <div className="mobile-navigation">{navigationCard}</div> : null}

      <div className="master-data-shell indicator-shell">
        {screens.lg ? (
          <div className="master-data-side">
            <Affix offsetTop={88}>{navigationCard}</Affix>
          </div>
        ) : null}

        <div className="master-data-main indicator-main">
          <Card title="指标基本信息" className="content-card" loading={detailLoading && !detail}>
            {detailError ? (
              <Alert type="error" showIcon message={detailError} />
            ) : detail ? (
              <Space direction="vertical" size={20} className="indicator-panel-stack">
                <Descriptions
                  size="small"
                  column={screens.xl ? 3 : screens.md ? 2 : 1}
                  items={[
                    { key: 'indicatorCode', label: '指标编码', children: renderCode(detail.basicInfo.indicatorCode) },
                    { key: 'indicatorName', label: '指标名称', children: detail.basicInfo.indicatorName },
                    { key: 'businessDomain', label: '业务领域', children: renderValue(detail.basicInfo.businessDomain) },
                    { key: 'definition', label: '指标定义', children: renderValue(detail.basicInfo.definition) },
                    { key: 'scope', label: '统计范围', children: renderValue(detail.basicInfo.scope) },
                    { key: 'formula', label: '计算公式', children: renderValue(detail.basicInfo.formula) },
                    { key: 'timeGranularity', label: '时间粒度', children: renderValue(detail.basicInfo.timeGranularity) },
                    { key: 'unit', label: '单位', children: renderValue(detail.basicInfo.unit) },
                    { key: 'sourceSystem', label: '来源系统', children: renderValue(detail.basicInfo.sourceSystem) },
                    { key: 'updateFrequency', label: '更新频率', children: renderValue(detail.basicInfo.updateFrequency) },
                    { key: 'owner', label: '负责人', children: renderValue(detail.basicInfo.owner) },
                    { key: 'status', label: '状态', children: renderStatusTag(detail.basicInfo.status) },
                    { key: 'effectiveDate', label: '生效日期', children: renderValue(detail.basicInfo.effectiveDate) },
                    { key: 'versionNo', label: '版本号', children: renderCode(detail.basicInfo.versionNo) },
                    { key: 'calcMode', label: '计算模式', children: renderValue(detail.basicInfo.calcMode) },
                    {
                      key: 'sourceFieldExamples',
                      label: '来源表字段样例',
                      children: detail.boundSourceFieldExamples.length ? (
                        <Space size={[8, 8]} wrap>
                          {detail.boundSourceFieldExamples.map((item) => (
                            <Text key={item} code>
                              {item}
                            </Text>
                          ))}
                        </Space>
                      ) : (
                        <Text type="secondary">当前没有绑定来源字段。</Text>
                      ),
                    },
                  ]}
                />
                <Space size={[8, 8]} wrap className="indicator-dimension-group">
                  {detail.dimensionGroups.length ? (
                    detail.dimensionGroups.map((group) => (
                      <Tag key={group.dimensionName} className="indicator-dimension-tag">
                        {group.dimensionName} · {group.valueCount} 个值
                      </Tag>
                    ))
                  ) : (
                    <Text type="secondary">当前没有维度明细。</Text>
                  )}
                </Space>
              </Space>
            ) : (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前没有可展示的指标定义。" />
            )}
          </Card>

          <Card
            title="执行记录"
            className="content-card content-card-table"
            extra={
              <Button type="primary" icon={<BarChartOutlined />} onClick={handleRunDemo} loading={runningDemo}>
                {runButtonLabel}
              </Button>
            }
          >
            <Space direction="vertical" size={16} className="indicator-panel-stack">
              {runError ? <Alert type="error" showIcon message={runError} /> : null}
              {runFeedback ? (
                <div className="indicator-inline-summary indicator-inline-summary-success">
                  <Text strong>{`演示批次 ${runFeedback.batchId}`}</Text>
                  <Text type="secondary">
                    {`步骤：${Object.entries(runFeedback.stepResults)
                      .map(([step, value]) => `${step}:${value.status}`)
                      .join(' / ')}`}
                  </Text>
                </div>
              ) : null}
              <Table
                rowKey="batchId"
                columns={executionColumns}
                dataSource={detail?.executionRecords ?? []}
                size="middle"
                pagination={false}
                scroll={{ x: 1280, y: executionScrollY }}
                locale={{ emptyText: executionEmptyText }}
              />
            </Space>
          </Card>

          <Card
            title={isDerivedIndicator ? '最近一次小时结果' : '最近一次批次结果'}
            className="content-card content-card-table"
            loading={detailLoading && !detail}
          >
            {detail ? (
              <Space direction="vertical" size={16} className="indicator-panel-stack">
                {latestBatchSummary ? (
                  isDerivedIndicator ? (
                    <>
                      <div className="indicator-result-strip">
                        <div className="indicator-result-strip-item">
                          <Text type="secondary">时间窗口</Text>
                          <Text strong>{derivedWindowLabel ?? '-'}</Text>
                        </div>
                        <div className="indicator-result-strip-item">
                          <Text type="secondary">场站结果</Text>
                          <Text strong>{detail.stationHourlyResults?.length ?? 0} 条</Text>
                        </div>
                        <div className="indicator-result-strip-item">
                          <Text type="secondary">场站单位</Text>
                          <Text strong>kW</Text>
                        </div>
                        <div className="indicator-result-strip-item">
                          <Text type="secondary">总结果单位</Text>
                          <Text strong>MW</Text>
                        </div>
                        <div className="indicator-result-strip-item">
                          <Text type="secondary">血缘条数</Text>
                          <Text strong>{latestBatchSummary.lineage_count} 条</Text>
                        </div>
                      </div>
                      <Table
                        rowKey="resultId"
                        columns={derivedStationColumns}
                        dataSource={detail.stationHourlyResults ?? []}
                        size="middle"
                        pagination={false}
                        scroll={{ x: 980, y: Math.max(220, Math.floor(resultTableScrollY * 0.6)) }}
                        locale={{ emptyText: '当前批次还没有生成场站级 1 小时结果。' }}
                      />
                      <Descriptions
                        size="small"
                        column={screens.xl ? 4 : screens.md ? 2 : 1}
                        items={[
                          { key: 'totalScope', label: '总结果 scope', children: renderCode(detail.totalHourlyResult?.scopeKey ?? null) },
                          { key: 'totalValue', label: '总结果值', children: renderValue(detail.totalHourlyResult?.value ?? null) },
                          { key: 'totalUnit', label: '总结果单位', children: renderValue(detail.totalHourlyResult?.unit ?? null) },
                          { key: 'totalBatch', label: '写入批次', children: renderCode(detail.totalHourlyResult?.batchId ?? null) },
                        ]}
                      />
                    </>
                  ) : (
                    <>
                      <div className="indicator-result-strip">
                        <div className="indicator-result-strip-item">
                          <Text type="secondary">结果条数</Text>
                          <Text strong>{latestBatchSummary.result_count} 条</Text>
                        </div>
                        <div className="indicator-result-strip-item">
                          <Text type="secondary">覆盖场站</Text>
                          <Text strong>{latestBatchSummary.station_count} 个</Text>
                        </div>
                        <div className="indicator-result-strip-item">
                          <Text type="secondary">时间范围</Text>
                          <Text strong>
                            {latestBatchSummary.min_ts ?? '-'} → {latestBatchSummary.max_ts ?? '-'}
                          </Text>
                        </div>
                        <div className="indicator-result-strip-item">
                          <Text type="secondary">统一单位</Text>
                          <Text strong>{latestBatchSummary.unit ?? '-'}</Text>
                        </div>
                        <div className="indicator-result-strip-item">
                          <Text type="secondary">血缘条数</Text>
                          <Text strong>{latestBatchSummary.lineage_count} 条</Text>
                        </div>
                      </div>
                      <Table
                        rowKey="resultId"
                        columns={resultColumns}
                        dataSource={detail.latestBatchResults}
                        size="middle"
                        pagination={false}
                        scroll={{ x: 1220, y: resultTableScrollY }}
                      />
                    </>
                  )
                ) : (
                  <Empty
                    image={Empty.PRESENTED_IMAGE_SIMPLE}
                    description={isDerivedIndicator ? '还没有成功的 1 小时派生结果。执行 demo_h1 任务后，这里会展示 3 条场站结果和 1 条总结果。' : '还没有成功批次结果。执行 demo 任务后，这里会优先展示最近一次成功批次。'}
                  />
                )}
              </Space>
            ) : null}
          </Card>

          <Card title={isDerivedIndicator ? '派生血缘链路' : '血缘关系网络图'} className="content-card" loading={detailLoading && !detail}>
            {detail ? (
              isDerivedIndicator && detail.lineageView ? (
                <Space direction="vertical" size={16} className="indicator-panel-stack">
                  <div className="indicator-result-strip">
                    <div className="indicator-result-strip-item">
                      <Text type="secondary">最新批次</Text>
                      <Text strong>{detail.lineageView.summary.latestBatchId ?? '-'}</Text>
                    </div>
                    <div className="indicator-result-strip-item">
                      <Text type="secondary">结果条数</Text>
                      <Text strong>{detail.lineageView.summary.resultCount} 条</Text>
                    </div>
                    <div className="indicator-result-strip-item">
                      <Text type="secondary">来源字段</Text>
                      <Text strong>{detail.lineageView.summary.sourceFieldCount} 个</Text>
                    </div>
                    <div className="indicator-result-strip-item">
                      <Text type="secondary">来源样例行</Text>
                      <Text strong>{detail.lineageView.summary.sourceRowCount} 条</Text>
                    </div>
                    <div className="indicator-result-strip-item">
                      <Text type="secondary">血缘样例</Text>
                      <Text strong>{detail.lineageView.summary.lineageCount} 条</Text>
                    </div>
                  </div>
                  <div className="indicator-lineage-graph indicator-lineage-graph-derived">
                    {(derivedLineageFlow?.columns ?? []).map((column, index) => (
                      <div key={column.id} className="indicator-lineage-column-wrap" data-stage={column.id}>
                        <div className="indicator-lineage-column">
                          <Text strong>{column.title}</Text>
                          <div className="indicator-lineage-node-list">
                            {column.nodes.length ? (
                              column.nodes.map((node) => (
                                <button
                                  key={node.id}
                                  type="button"
                                  className="indicator-lineage-node"
                                  onClick={() => setSelectedGraphNode(node)}
                                >
                                  <span className="indicator-lineage-node-title">{node.label}</span>
                                  <span className="indicator-lineage-node-meta">{renderStatusTag(node.status)}</span>
                                </button>
                              ))
                            ) : (
                              <div className="indicator-lineage-node indicator-lineage-node-empty">暂无节点</div>
                            )}
                          </div>
                        </div>
                        {index < (derivedLineageFlow?.columns.length ?? 0) - 1 ? (
                          <div className="indicator-lineage-connector">
                            <ApartmentOutlined />
                            <Text type="secondary">推导</Text>
                          </div>
                        ) : null}
                      </div>
                    ))}
                  </div>
                  <Table
                    rowKey="bindingId"
                    columns={bindingColumns}
                    dataSource={detail.lineageView.sourceFields}
                    size="small"
                    pagination={false}
                    scroll={{ x: 1080, y: 220 }}
                    locale={{ emptyText: '当前没有可展示的来源字段。' }}
                  />
                  <Table
                    rowKey={(record) => record.lineageId}
                    columns={derivedLineageColumns}
                    dataSource={detail.lineageView.sampleRows}
                    size="small"
                    pagination={false}
                    scroll={{ x: 1480, y: Math.max(280, Math.floor(resultTableScrollY * 0.8)) }}
                    locale={{ emptyText: '当前没有可展示的派生血缘样例。' }}
                  />
                </Space>
              ) : (
                <Space direction="vertical" size={16} className="indicator-panel-stack">
                  <div className="indicator-lineage-graph">
                    {lineGraphColumns.map((column, index) => (
                      <div key={column.id} className="indicator-lineage-column-wrap">
                        <div className="indicator-lineage-column">
                          <Text strong>{column.title}</Text>
                          <div className="indicator-lineage-node-list">
                            {column.nodes.length ? (
                              column.nodes.map((node) => (
                                <button
                                  key={node.id}
                                  type="button"
                                  className="indicator-lineage-node"
                                  onClick={() => setSelectedGraphNode(node)}
                                >
                                  <span className="indicator-lineage-node-title">{node.label}</span>
                                  <span className="indicator-lineage-node-meta">{renderStatusTag(node.status)}</span>
                                </button>
                              ))
                            ) : (
                              <div className="indicator-lineage-node indicator-lineage-node-empty">暂无节点</div>
                            )}
                          </div>
                        </div>
                        {index < lineGraphColumns.length - 1 ? (
                          <div className="indicator-lineage-connector">
                            <ApartmentOutlined />
                            <Text type="secondary">关联</Text>
                          </div>
                        ) : null}
                      </div>
                    ))}
                  </div>
                  <div className="indicator-lineage-edge-tags">
                    {detail.lineageGraph.edges.map((edge) => (
                      <Tag key={`${edge.source}-${edge.target}`} color="blue">
                        {edge.label}
                      </Tag>
                    ))}
                  </div>
                </Space>
              )
            ) : (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前没有可展示的血缘节点。" />
            )}
          </Card>
        </div>
      </div>

      <Drawer
        title={selectedExecutionBatchId ? `批次结果 · ${selectedExecutionBatchId}` : '批次结果'}
        open={Boolean(selectedExecutionBatchId)}
        width={screens.xl ? 720 : screens.md ? 560 : '100vw'}
        onClose={() => {
          setSelectedExecutionBatchId(null);
          setExecutionDetail(null);
          setExecutionDetailError(null);
        }}
      >
        {executionDetailError ? (
          <Alert type="error" showIcon message={executionDetailError} />
        ) : executionDetailLoading ? (
          <Card loading />
        ) : executionDetail ? (
          <Space direction="vertical" size={20} className="drawer-body">
            <Descriptions
              size="small"
              column={1}
              items={[
                { key: 'batchId', label: '执行批次', children: renderCode(executionDetail.executionRecord.batchId) },
                { key: 'task', label: '任务', children: renderValue(executionDetail.executionRecord.taskLabel) },
                { key: 'status', label: '执行状态', children: renderStatusTag(executionDetail.executionRecord.status) },
                {
                  key: 'resultBatchId',
                  label: '结果批次',
                  children: renderCode(executionDetail.storedResult.resultBatchId),
                },
                {
                  key: 'reportPath',
                  label: '运行报告',
                  children: renderValue(executionDetail.storedResult.reportPath),
                },
                {
                  key: 'acceptanceReportPath',
                  label: '验收报告',
                  children: renderValue(executionDetail.storedResult.acceptanceReportPath),
                },
              ]}
            />

            <div className="indicator-result-strip">
              <div className="indicator-result-strip-item">
                <Text type="secondary">结果条数</Text>
                <Text strong>{executionDetail.storedResult.resultRowCount} 条</Text>
              </div>
              <div className="indicator-result-strip-item">
                <Text type="secondary">覆盖场站</Text>
                <Text strong>{executionDetail.storedResult.resultStationCount} 个</Text>
              </div>
              <div className="indicator-result-strip-item">
                <Text type="secondary">血缘条数</Text>
                <Text strong>{executionDetail.storedResult.lineageRowCount} 条</Text>
              </div>
              <div className="indicator-result-strip-item">
                <Text type="secondary">时间范围</Text>
                <Text strong>
                  {executionDetail.storedResult.resultMinTs ?? '-'} → {executionDetail.storedResult.resultMaxTs ?? '-'}
                </Text>
              </div>
            </div>

            <Tabs
              items={[
                {
                  key: 'batch-results',
                  label: '批次结果',
                  children: executionDetail.batchResults.length ? (
                    <Table
                      rowKey="resultId"
                      columns={resultColumns}
                      dataSource={executionDetail.batchResults}
                      size="small"
                      pagination={false}
                      scroll={{ x: 1220, y: Math.max(300, Math.floor(viewportHeight * 0.4)) }}
                    />
                  ) : (
                    <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="这个执行批次当前没有写出指标结果。" />
                  ),
                },
                {
                  key: 'batch-lineage',
                  label: isDerivedIndicator ? '批次血缘样例' : '批次血缘',
                  children: executionDetail.batchLineageSamples.length ? (
                    <Table
                      rowKey={(record) => record.lineageId}
                      columns={isDerivedIndicator ? derivedLineageColumns : lineageColumns}
                      dataSource={executionDetail.batchLineageSamples}
                      size="small"
                      pagination={false}
                      scroll={{ x: isDerivedIndicator ? 1480 : 1320, y: Math.max(260, Math.floor(viewportHeight * 0.36)) }}
                    />
                  ) : (
                    <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="这个执行批次当前没有单独存储血缘样例。" />
                  ),
                },
                {
                  key: 'step-results',
                  label: '执行步骤',
                  children: Object.entries(executionDetail.storedResult.stepResults).length ? (
                    <Table
                      rowKey={(record) => record.step}
                      size="small"
                      pagination={false}
                      dataSource={Object.entries(executionDetail.storedResult.stepResults).map(([step, value]) => ({
                        step,
                        status: value.status ?? 'UNKNOWN',
                        detail: value.detail ?? '',
                      }))}
                      columns={[
                        { title: '步骤', dataIndex: 'step', key: 'step', width: 180, render: renderCode },
                        { title: '状态', dataIndex: 'status', key: 'status', width: 120, render: renderStatusTag },
                        { title: '说明', dataIndex: 'detail', key: 'detail' },
                      ]}
                    />
                  ) : (
                    <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前没有单独存储的执行步骤明细。" />
                  ),
                },
                {
                  key: 'acceptance',
                  label: '验收结果',
                  children: executionDetail.storedResult.acceptance.length ? (
                    <Table
                      rowKey={(record) => `${record.name}-${record.status}`}
                      size="small"
                      pagination={false}
                      dataSource={executionDetail.storedResult.acceptance}
                      columns={[
                        { title: '检查项', dataIndex: 'name', key: 'name', width: 180 },
                        { title: '状态', dataIndex: 'status', key: 'status', width: 120, render: renderStatusTag },
                        { title: '说明', dataIndex: 'detail', key: 'detail' },
                      ]}
                    />
                  ) : (
                    <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="这个批次没有验收结果或尚未存储验收快照。" />
                  ),
                },
              ]}
            />
          </Space>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="点击执行记录中的详情后，在这里查看批次结果。" />
        )}
      </Drawer>

      <Drawer
        title={selectedGraphNode ? `节点详情 · ${selectedGraphNode.label}` : '节点详情'}
        open={Boolean(selectedGraphNode)}
        width={screens.xl ? 460 : screens.md ? 420 : '100vw'}
        onClose={() => setSelectedGraphNode(null)}
      >
        {selectedGraphNode ? (
          <Space direction="vertical" size={20} className="drawer-body">
            <Descriptions
              size="small"
              column={1}
              items={[
                { key: 'nodeType', label: '节点类型', children: selectedGraphNode.type },
                { key: 'nodeLabel', label: '节点标题', children: selectedGraphNode.label },
                { key: 'status', label: '状态', children: renderStatusTag(selectedGraphNode.status) },
              ]}
            />
            <Descriptions
              size="small"
              column={1}
              items={objectEntries(selectedGraphNode.meta).map(([key, value]) => ({
                key,
                label: key,
                children:
                  key.toLowerCase().includes('id') || key.toLowerCase().includes('code') || key.toLowerCase().includes('field')
                    ? renderCode(value as string)
                    : renderValue(value as string),
              }))}
            />
          </Space>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="点击血缘网络图节点后，在这里查看字段详情。" />
        )}
      </Drawer>
    </PageContainer>
  );
}

export default IndicatorProcessingPage;
