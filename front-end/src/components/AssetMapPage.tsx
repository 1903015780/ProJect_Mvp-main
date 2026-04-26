import { Component, type KeyboardEvent, type ReactNode, useEffect, useMemo, useState } from 'react';
import { Sankey } from '@ant-design/charts';
import {
  Alert,
  Card,
  Empty,
  Grid,
  Space,
  Tabs,
  Tag,
  Timeline,
  Typography,
} from 'antd';
import { PageContainer } from '@ant-design/pro-components';
import {
  getAssetMapOverview,
  type AssetCategoryGroup,
  type AssetMapJumpView,
  type AssetMapOverviewResponse,
  type ClosedLoopEvidence,
  type DataFlowStage,
  type RecentBatch,
} from '../api/assetMap';

const { Text, Paragraph, Title } = Typography;

type AssetMapPageProps = {
  onNavigate: (view: AssetMapJumpView) => void;
};

const flowStatusTagColor = {
  READY: 'success',
  PARTIAL: 'warning',
  EMPTY: 'default',
} as const;

class ChartErrorBoundary extends Component<{ fallback: ReactNode; children: ReactNode }, { hasError: boolean }> {
  constructor(props: { fallback: ReactNode; children: ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback;
    }
    return this.props.children;
  }
}

function formatNumber(value: number | null | undefined) {
  if (value === null || value === undefined) {
    return '-';
  }
  return new Intl.NumberFormat('zh-CN').format(value);
}

function formatTimestamp(value: string | null | undefined) {
  if (!value) {
    return '-';
  }
  return value.replace('T', ' ').replace(/:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?$/, (match) => match);
}

function renderBatchStatus(status: string | null | undefined) {
  if (!status) {
    return <Tag>暂无</Tag>;
  }
  if (status === 'SUCCESS' || status === 'OK') {
    return <Tag color="success">{status}</Tag>;
  }
  if (status === 'RUNNING') {
    return <Tag color="processing">RUNNING</Tag>;
  }
  if (status === 'FAILED' || status === 'ERROR') {
    return <Tag color="error">{status}</Tag>;
  }
  return <Tag>{status}</Tag>;
}

function renderFlowStatus(status: string) {
  const color = flowStatusTagColor[status as keyof typeof flowStatusTagColor];
  return <Tag color={color}>{status}</Tag>;
}

function onKeyboardActivate(event: KeyboardEvent<HTMLDivElement>, action: () => void) {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    action();
  }
}

function buildSankeyLinks(stages: DataFlowStage[]) {
  return stages.slice(0, -1).map((stage, index) => ({
    source: stage.label,
    target: stages[index + 1].label,
    value: 1,
  }));
}

function flowFallback(stages: DataFlowStage[], onNavigate: (view: AssetMapJumpView) => void) {
  return (
    <div className="asset-map-flow-stages">
      {stages.map((stage) => (
        <div
          key={stage.key}
          className="asset-map-flow-stage"
          role="button"
          tabIndex={0}
          onClick={() => onNavigate(stage.jumpView)}
          onKeyDown={(event) => onKeyboardActivate(event, () => onNavigate(stage.jumpView))}
        >
          <Space size={8} wrap>
            <Text strong>{stage.label}</Text>
            {renderFlowStatus(stage.status)}
          </Space>
          <Title level={4} className="asset-map-card-metric">
            {formatNumber(stage.rowCount)}
          </Title>
          <Text type="secondary">
            {stage.tableCount ? `${stage.tableCount} 张表 · ` : ''}
            点击进入对应能力页继续核对
          </Text>
        </div>
      ))}
    </div>
  );
}

function renderEvidenceCard(item: ClosedLoopEvidence, onNavigate: (view: AssetMapJumpView) => void) {
  const latestValue =
    item.latestValue === null || item.latestValue === undefined ? '-' : item.latestValue.toLocaleString('zh-CN');
  return (
    <div
      key={item.stationCode}
      className="asset-map-evidence-card"
      role="button"
      tabIndex={0}
      onClick={() => onNavigate('indicator-processing')}
      onKeyDown={(event) => onKeyboardActivate(event, () => onNavigate('indicator-processing'))}
    >
      <div className="asset-map-evidence-header">
        <div>
          <Text strong>{item.stationName}</Text>
          <div>
            <Text type="secondary" code>
              {item.stationCode}
            </Text>
          </div>
        </div>
        {renderBatchStatus(item.resultStatus)}
      </div>
      <Text type="secondary">{item.indicatorLabel}</Text>
      <Title level={2} className="asset-map-evidence-value">
        {latestValue}
        <Text className="asset-map-evidence-unit">{item.unit ?? ''}</Text>
      </Title>
      <div className="asset-map-evidence-meta">
        <div>
          <Text type="secondary">来源测点</Text>
          <div>
            <Text code>{item.sourcePointId ?? '-'}</Text>
          </div>
        </div>
        <div>
          <Text type="secondary">物理装置</Text>
          <div>
            <Text>{item.physicalDeviceName ?? item.signalName ?? '-'}</Text>
          </div>
        </div>
        <div>
          <Text type="secondary">结果时间</Text>
          <div>
            <Text>{formatTimestamp(item.ts)}</Text>
          </div>
        </div>
        <div>
          <Text type="secondary">批次</Text>
          <div>
            <Text code>{item.batchId ?? '-'}</Text>
          </div>
        </div>
      </div>
    </div>
  );
}

function renderCategoryTab(group: AssetCategoryGroup, onNavigate: (view: AssetMapJumpView) => void) {
  if (!group.items.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前分类还没有可展示记录。" />;
  }

  return (
    <div className="asset-map-category-grid">
      {group.items.map((item) => (
        <div
          key={item.key}
          className="asset-map-category-card"
          role="button"
          tabIndex={0}
          onClick={() => onNavigate(item.jumpView)}
          onKeyDown={(event) => onKeyboardActivate(event, () => onNavigate(item.jumpView))}
        >
          <Space size={8} wrap>
            <Text strong>{item.label}</Text>
            <Tag color={item.status === 'READY' ? 'success' : 'default'}>{item.status}</Tag>
          </Space>
          <Title level={4} className="asset-map-card-metric">
            {formatNumber(item.recordCount)}
          </Title>
          <Text type="secondary">
            {item.targetTable} · 点击切到 {item.jumpView === 'master-data' ? '主数据' : item.jumpView}
          </Text>
        </div>
      ))}
    </div>
  );
}

function renderBatchTimeline(batches: RecentBatch[]) {
  if (!batches.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前还没有批次记录。" />;
  }

  return (
    <Timeline
      items={batches.map((batch) => ({
        color:
          batch.status === 'SUCCESS'
            ? 'green'
            : batch.status === 'FAILED' || batch.status === 'ERROR'
              ? 'red'
              : 'blue',
        children: (
          <div className="asset-map-timeline-item">
            <Space size={8} wrap>
              {renderBatchStatus(batch.status)}
              <Text strong>{batch.batchType}</Text>
              <Text code>{batch.batchId}</Text>
            </Space>
            <Text type="secondary">
              {formatTimestamp(batch.startedAt)}
              {batch.finishedAt ? ` → ${formatTimestamp(batch.finishedAt)}` : ''}
            </Text>
            {batch.note ? <Paragraph className="asset-map-timeline-note">{batch.note}</Paragraph> : null}
          </div>
        ),
      }))}
    />
  );
}

function AssetMapPage({ onNavigate }: AssetMapPageProps) {
  const screens = Grid.useBreakpoint();
  const [overview, setOverview] = useState<AssetMapOverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function loadOverview() {
      setLoading(true);
      setError(null);
      try {
        const payload = await getAssetMapOverview();
        if (!cancelled) {
          setOverview(payload);
        }
      } catch (requestError) {
        if (!cancelled) {
          setError(requestError instanceof Error ? requestError.message : '资产地图加载失败。');
        }
      } finally {
        if (!cancelled) {
          setLoading(false);
        }
      }
    }

    loadOverview();
    return () => {
      cancelled = true;
    };
  }, []);

  const stats = overview?.pageStats ?? {
    units: 0,
    stations: 0,
    phases: 0,
    equipmentRows: 0,
    pointsTotal: 0,
    pointsConfirmed: 0,
    indicatorsConfigured: 0,
    dictCodes: 0,
    latestSuccessfulBatch: null,
  };
  const sectionErrors = overview?.sectionErrors ?? {};
  const coldStart =
    !loading &&
    !error &&
    stats.pointsTotal > 0 &&
    (overview?.dataFlow.find((item) => item.key === 'raw')?.rowCount ?? 0) === 0 &&
    (overview?.dataFlow.find((item) => item.key === 'result')?.rowCount ?? 0) === 0 &&
    (overview?.closedLoopEvidence.length ?? 0) === 0;
  const statItems = [
    { key: 'units', label: '三级单位', value: formatNumber(stats.units) },
    { key: 'stations', label: '场站', value: formatNumber(stats.stations) },
    { key: 'phases', label: '分期', value: formatNumber(stats.phases) },
    { key: 'equipmentRows', label: '设备记录', value: formatNumber(stats.equipmentRows) },
    { key: 'pointsTotal', label: '测点总数', value: formatNumber(stats.pointsTotal) },
    { key: 'pointsConfirmed', label: '已确认测点', value: formatNumber(stats.pointsConfirmed) },
    { key: 'indicatorsConfigured', label: '指标配置', value: formatNumber(stats.indicatorsConfigured) },
    { key: 'dictCodes', label: '字典值', value: formatNumber(stats.dictCodes) },
  ];
  const categoryTabs = useMemo(
    () =>
      (overview?.assetCategories ?? []).map((group) => ({
        key: group.groupKey,
        label: `${group.groupLabel} · ${formatNumber(group.items.reduce((total, item) => total + item.recordCount, 0))}`,
        children: renderCategoryTab(group, onNavigate),
      })),
    [onNavigate, overview?.assetCategories],
  );
  const sankeyLinks = useMemo(() => buildSankeyLinks(overview?.dataFlow ?? []), [overview?.dataFlow]);
  const sankeyConfig = useMemo(
    () => ({
      data: sankeyLinks,
      height: screens.xl ? 280 : 240,
      layout: {
        nodeAlign: 'justify' as const,
        nodeWidth: 18,
        nodePadding: 28,
      },
    }),
    [sankeyLinks, screens.xl],
  );
  const partialErrorKeys = Object.keys(sectionErrors);

  return (
    <PageContainer
      ghost
      title="资产地图"
      subTitle="数据底座覆盖的全部资产与最近一次跑通闭环的证据"
      extra={[]}
      content={
        <div className="page-header-content">
          <div className="page-header-description">
            这是数据底座的一屏总览。上面看覆盖规模，中间看最近一次 TRD-001 闭环证据，下面把你带回主数据、
            测点、质量检核和指标加工四个能力页继续核对。
          </div>
          <div className="asset-map-stat-strip">
            {statItems.map((item) => (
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
              stats.latestSuccessfulBatch ? 'page-status-strip page-status-strip-success' : 'page-status-strip'
            }
          >
            <div className="page-status-stack">
              <Space size={12} wrap className="page-status-header">
                {renderBatchStatus(stats.latestSuccessfulBatch?.status ?? null)}
                <Text strong>
                  {stats.latestSuccessfulBatch
                    ? `最近成功批次 ${stats.latestSuccessfulBatch.batchId}`
                    : '当前还没有成功批次，资产地图会先展示主数据和测点覆盖。'}
                </Text>
              </Space>
              <Text type="secondary" className="page-status-note">
                {stats.latestSuccessfulBatch
                  ? `${formatTimestamp(stats.latestSuccessfulBatch.startedAt)} 开始，${stats.latestSuccessfulBatch.finishedAt ? formatTimestamp(stats.latestSuccessfulBatch.finishedAt) : '仍在运行中'}。`
                  : '先执行历史导入和样例指标批次，首页里的闭环证据、数据流动和时间线会自动补齐。'}
              </Text>
              {stats.latestSuccessfulBatch?.note ? (
                <Text type="secondary" className="page-status-note">
                  {stats.latestSuccessfulBatch.note}
                </Text>
              ) : null}
            </div>
          </div>
          {coldStart ? (
            <Alert
              type="info"
              showIcon
              message="当前是冷启动状态"
              description="主数据和测点目录已经就位，但原始时序与指标结果还没落库。运行 `python pipeline/20_indicator_batch.py --task demo` 后，这一页会出现最新闭环证据和批次时间线。"
            />
          ) : null}
          {partialErrorKeys.length ? (
            <Alert
              type="warning"
              showIcon
              message="部分模块已降级展示"
              description={`当前有 ${partialErrorKeys.length} 个区块读数失败，其余区块继续展示。失败区块会在卡片内给出具体原因。`}
            />
          ) : null}
          {error ? <Alert type="error" showIcon message={error} /> : null}
        </div>
      }
    >
      <div className="asset-map-stack">
        <Card
          title="闭环证据"
          className="content-card"
          loading={loading && !overview}
          extra={<Text type="secondary">最新一批 TRD-001 结果，直接回看物理装置</Text>}
        >
          {sectionErrors.closedLoopEvidence ? (
            <Alert type="error" showIcon message={sectionErrors.closedLoopEvidence} />
          ) : overview?.closedLoopEvidence.length ? (
            <div className="asset-map-evidence-grid">
              {overview.closedLoopEvidence.map((item) => renderEvidenceCard(item, onNavigate))}
            </div>
          ) : (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前没有闭环证据。先执行指标样例批次，再回来验收。" />
          )}
        </Card>

        <Card
          title="数据流动"
          className="content-card"
          loading={loading && !overview}
          extra={<Text type="secondary">主数据 → 测点目录 → 原始时序 → 指标结果</Text>}
        >
          {sectionErrors.dataFlow ? (
            <Alert type="error" showIcon message={sectionErrors.dataFlow} />
          ) : overview?.dataFlow.length ? (
            <div className="asset-map-flow-panel">
              {sankeyLinks.length ? (
                <ChartErrorBoundary
                  fallback={
                    <div className="asset-map-sankey-fallback">
                      <Text type="secondary">Sankey 图表渲染失败，已回退到下方简版流转条。</Text>
                    </div>
                  }
                >
                  <div className="asset-map-sankey-shell">
                    <Sankey {...sankeyConfig} />
                  </div>
                </ChartErrorBoundary>
              ) : null}
              {flowFallback(overview.dataFlow, onNavigate)}
            </div>
          ) : (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前没有可展示的数据流动。"/>
          )}
        </Card>

        <Card
          title="资产分类全景"
          className="content-card"
          loading={loading && !overview}
          extra={<Text type="secondary">按组织、设备、测点、指标、字典五组资产回看</Text>}
        >
          {sectionErrors.assetCategories ? (
            <Alert type="error" showIcon message={sectionErrors.assetCategories} />
          ) : categoryTabs.length ? (
            <Tabs items={categoryTabs} />
          ) : (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前没有分类资产可展示。" />
          )}
        </Card>

        <Card
          title="最近批次时间线"
          className="content-card"
          loading={loading && !overview}
          extra={<Text type="secondary">最近 10 条 log_batch 记录</Text>}
        >
          {sectionErrors.recentBatches ? (
            <Alert type="error" showIcon message={sectionErrors.recentBatches} />
          ) : (
            renderBatchTimeline(overview?.recentBatches ?? [])
          )}
        </Card>
      </div>
    </PageContainer>
  );
}

export default AssetMapPage;
