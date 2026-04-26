import { startTransition, useDeferredValue, useEffect, useMemo, useState } from 'react';
import {
  Affix,
  Alert,
  Badge,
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
  SafetyCertificateOutlined,
  OrderedListOutlined,
  ProfileOutlined,
  ReadOutlined,
} from '@ant-design/icons';
import { PageContainer } from '@ant-design/pro-components';
import {
  getQualityBatchDetail,
  getQualityOverview,
  getQualityTaskDetail,
  type QualityBatchDetailResponse,
  type QualityBatchRecord,
  type QualityCounts,
  type QualityOverviewResponse,
  type QualityRuleDefinition,
  type QualityRuleResult,
  type QualityTaskDetailResponse,
} from '../api/quality';

const { Search } = Input;
const { Text, Title, Paragraph } = Typography;

function getInitialTaskName() {
  if (typeof window === 'undefined') {
    return null;
  }
  return new URLSearchParams(window.location.search).get('qualityTask');
}

function getViewportHeight() {
  return typeof window === 'undefined' ? 900 : window.innerHeight;
}

function renderStatusTag(status: string | null | undefined) {
  if (!status) {
    return <Tag>暂无</Tag>;
  }
  if (status === 'PASS' || status === 'SUCCESS') {
    return <Tag color="success">{status}</Tag>;
  }
  if (status === 'WARN') {
    return <Tag color="warning">{status}</Tag>;
  }
  if (status === 'ERROR' || status === 'FAILED') {
    return <Tag color="error">{status}</Tag>;
  }
  if (status === 'SHOWCASE') {
    return <Tag color="processing">展示实例</Tag>;
  }
  return <Tag>{status}</Tag>;
}

function renderCountStrip(counts?: QualityCounts | null) {
  if (!counts) {
    return (
      <div className="quality-inline-stats">
        <div className="quality-inline-stat">
          <Text type="secondary">规则数</Text>
          <Text strong>-</Text>
        </div>
        <div className="quality-inline-stat">
          <Text type="secondary">ERROR</Text>
          <Text strong>-</Text>
        </div>
        <div className="quality-inline-stat">
          <Text type="secondary">WARN</Text>
          <Text strong>-</Text>
        </div>
        <div className="quality-inline-stat">
          <Text type="secondary">命中行数</Text>
          <Text strong>-</Text>
        </div>
      </div>
    );
  }
  return (
    <div className="quality-inline-stats">
      <div className="quality-inline-stat">
        <Text type="secondary">规则数</Text>
        <Text strong>{counts.ruleCount}</Text>
      </div>
      <div className="quality-inline-stat">
        <Text type="secondary">ERROR</Text>
        <Text strong>{counts.errorRuleCount}</Text>
      </div>
      <div className="quality-inline-stat">
        <Text type="secondary">WARN</Text>
        <Text strong>{counts.warnRuleCount}</Text>
      </div>
      <div className="quality-inline-stat">
        <Text type="secondary">命中行数</Text>
        <Text strong>{counts.hitRowCount}</Text>
      </div>
    </div>
  );
}

function sampleRowPreview(rule: QualityRuleResult) {
  if (!rule.sampleRows.length) {
    return <Text type="secondary">当前没有样例行。</Text>;
  }
  const firstRow = rule.sampleRows[0];
  return (
    <Space size={[8, 8]} wrap>
      {Object.entries(firstRow).map(([key, value]) => (
        <Text key={`${rule.ruleId}-${key}`} code>
          {`${key}=${value ?? '-'}`}
        </Text>
      ))}
    </Space>
  );
}

function QualityCheckPage() {
  const screens = Grid.useBreakpoint();
  const [viewportHeight, setViewportHeight] = useState(getViewportHeight);
  const [searchKeyword, setSearchKeyword] = useState('');
  const [selectedTaskName, setSelectedTaskName] = useState<string | null>(getInitialTaskName);
  const [selectedBatchId, setSelectedBatchId] = useState<string | null>(null);
  const [showBatchDrawer, setShowBatchDrawer] = useState(false);
  const [overview, setOverview] = useState<QualityOverviewResponse | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(true);
  const [overviewError, setOverviewError] = useState<string | null>(null);
  const [detailMap, setDetailMap] = useState<Record<string, QualityTaskDetailResponse>>({});
  const [detailLoadingMap, setDetailLoadingMap] = useState<Record<string, boolean>>({});
  const [detailErrorMap, setDetailErrorMap] = useState<Record<string, string>>({});
  const [batchDetailMap, setBatchDetailMap] = useState<Record<string, QualityBatchDetailResponse>>({});
  const [batchLoadingMap, setBatchLoadingMap] = useState<Record<string, boolean>>({});
  const [batchErrorMap, setBatchErrorMap] = useState<Record<string, string>>({});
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
        const payload = await getQualityOverview();
        if (!cancelled) {
          setOverview(payload);
        }
      } catch (error) {
        if (!cancelled) {
          setOverviewError(error instanceof Error ? error.message : '质量检核概览加载失败。');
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
  }, []);

  const filteredTasks = useMemo(
    () =>
      (overview?.tasks ?? []).filter((task) => {
        if (!deferredSearchKeyword) {
          return true;
        }
        return (
          task.displayName.toLowerCase().includes(deferredSearchKeyword) ||
          task.name.toLowerCase().includes(deferredSearchKeyword) ||
          (task.description ?? '').toLowerCase().includes(deferredSearchKeyword) ||
          (task.taskTypeLabel ?? '').toLowerCase().includes(deferredSearchKeyword)
        );
      }),
    [deferredSearchKeyword, overview],
  );

  useEffect(() => {
    if (!filteredTasks.length) {
      return;
    }
    const existing = filteredTasks.some((task) => task.name === selectedTaskName);
    if (!existing) {
      const preferred =
        filteredTasks.find((task) => task.enabledForExecution && task.latestBatchId) ??
        filteredTasks.find((task) => task.enabledForExecution) ??
        filteredTasks[0];
      startTransition(() => {
        setSelectedTaskName(preferred.name);
      });
    }
  }, [filteredTasks, selectedTaskName]);

  useEffect(() => {
    if (!selectedTaskName || detailMap[selectedTaskName]) {
      return;
    }

    const taskName = selectedTaskName;
    let cancelled = false;
    async function loadDetail() {
      setDetailLoadingMap((current) => ({ ...current, [taskName]: true }));
      setDetailErrorMap((current) => ({ ...current, [taskName]: '' }));
      try {
        const payload = await getQualityTaskDetail(taskName);
        if (!cancelled) {
          setDetailMap((current) => ({ ...current, [taskName]: payload }));
        }
      } catch (error) {
        if (!cancelled) {
          setDetailErrorMap((current) => ({
            ...current,
            [taskName]: error instanceof Error ? error.message : '任务详情加载失败。',
          }));
        }
      } finally {
        if (!cancelled) {
          setDetailLoadingMap((current) => ({ ...current, [taskName]: false }));
        }
      }
    }
    loadDetail();
    return () => {
      cancelled = true;
    };
  }, [detailMap, selectedTaskName]);

  useEffect(() => {
    if (!showBatchDrawer || !selectedBatchId || batchDetailMap[selectedBatchId]) {
      return;
    }

    const batchId = selectedBatchId;
    let cancelled = false;
    async function loadBatchDetail() {
      setBatchLoadingMap((current) => ({ ...current, [batchId]: true }));
      setBatchErrorMap((current) => ({ ...current, [batchId]: '' }));
      try {
        const payload = await getQualityBatchDetail(batchId);
        if (!cancelled) {
          setBatchDetailMap((current) => ({ ...current, [batchId]: payload }));
        }
      } catch (error) {
        if (!cancelled) {
          setBatchErrorMap((current) => ({
            ...current,
            [batchId]: error instanceof Error ? error.message : '批次详情加载失败。',
          }));
        }
      } finally {
        if (!cancelled) {
          setBatchLoadingMap((current) => ({ ...current, [batchId]: false }));
        }
      }
    }
    loadBatchDetail();
    return () => {
      cancelled = true;
    };
  }, [batchDetailMap, selectedBatchId, showBatchDrawer]);

  useEffect(() => {
    if (!selectedTaskName) {
      return;
    }
    const params = new URLSearchParams(window.location.search);
    params.set('qualityTask', selectedTaskName);
    const queryString = params.toString();
    const nextUrl = queryString ? `${window.location.pathname}?${queryString}` : window.location.pathname;
    window.history.replaceState({}, '', nextUrl);
  }, [selectedTaskName]);

  const selectedTaskDetail = selectedTaskName ? detailMap[selectedTaskName] : null;
  const selectedTask = selectedTaskDetail?.task ?? filteredTasks.find((task) => task.name === selectedTaskName) ?? null;
  const selectedBatchDetail = selectedBatchId ? batchDetailMap[selectedBatchId] : null;
  const selectedBatchLoading = selectedBatchId ? batchLoadingMap[selectedBatchId] : false;
  const selectedBatchError = selectedBatchId ? batchErrorMap[selectedBatchId] : null;
  const batchTableScrollY = Math.max(280, viewportHeight - 420);
  const ruleTableScrollY = Math.max(320, viewportHeight - 430);

  const taskGroups = useMemo(
    () =>
      (overview?.taskTypes ?? []).map((group) => ({
        ...group,
        tasks: filteredTasks.filter((task) => task.taskType === group.key),
      })),
    [filteredTasks, overview],
  );

  const recentBatchColumns: ColumnsType<QualityBatchRecord> = [
    {
      title: '批次',
      key: 'batch',
      render: (_, record) => (
        <Space direction="vertical" size={2}>
          <Button
            type="link"
            size="small"
            style={{ paddingInline: 0 }}
            onClick={() => {
              setSelectedBatchId(record.batchId);
              setShowBatchDrawer(true);
            }}
          >
            {record.batchId}
          </Button>
          <Text type="secondary">{record.startedAt ?? record.createdAt ?? '-'}</Text>
        </Space>
      ),
      width: 220,
    },
    {
      title: '运行状态',
      dataIndex: 'runStatus',
      key: 'runStatus',
      render: (value) => renderStatusTag(value),
      width: 120,
    },
    {
      title: '质量结论',
      dataIndex: 'qualityStatus',
      key: 'qualityStatus',
      render: (value) => renderStatusTag(value),
      width: 120,
    },
    {
      title: '规则分布',
      key: 'counts',
      render: (_, record) => (
        <Space size={[8, 8]} wrap>
          <Badge color="#ff4d4f" text={`ERROR ${record.errorRuleCount}`} />
          <Badge color="#faad14" text={`WARN ${record.warnRuleCount}`} />
          <Badge color="#52c41a" text={`PASS ${record.passRuleCount}`} />
        </Space>
      ),
      width: 260,
    },
    {
      title: '命中行数',
      dataIndex: 'hitRowCount',
      key: 'hitRowCount',
      width: 120,
    },
    {
      title: '说明',
      dataIndex: 'note',
      key: 'note',
      ellipsis: true,
    },
  ];

  const ruleColumns: ColumnsType<QualityRuleDefinition> = [
    {
      title: '规则',
      key: 'rule',
      render: (_, record) => (
        <Space direction="vertical" size={2}>
          <Text strong>{record.displayName}</Text>
          <Text type="secondary" code>
            {record.id} / {record.name}
          </Text>
        </Space>
      ),
      width: 260,
    },
    {
      title: 'Layer',
      dataIndex: 'layer',
      key: 'layer',
      width: 88,
      render: (value) => <Tag>{value}</Tag>,
    },
    {
      title: 'Severity',
      dataIndex: 'severity',
      key: 'severity',
      width: 110,
      render: (value) => renderStatusTag(value),
    },
    {
      title: '治理目的',
      dataIndex: 'businessPurpose',
      key: 'businessPurpose',
      ellipsis: true,
    },
    {
      title: '决策影响',
      dataIndex: 'decisionImpact',
      key: 'decisionImpact',
      ellipsis: true,
    },
  ];

  const reportRuleColumns: ColumnsType<QualityRuleResult> = [
    {
      title: '规则',
      key: 'rule',
      render: (_, record) => (
        <Space direction="vertical" size={2}>
          <Text strong>{record.displayName}</Text>
          <Text type="secondary" code>
            {record.ruleId} / {record.ruleName}
          </Text>
        </Space>
      ),
      width: 280,
    },
    {
      title: '状态',
      dataIndex: 'status',
      key: 'status',
      width: 100,
      render: (value) => renderStatusTag(value),
    },
    {
      title: '命中行数',
      dataIndex: 'rowCount',
      key: 'rowCount',
      width: 110,
    },
    {
      title: '说明',
      key: 'message',
      render: (_, record) =>
        record.message ? (
          <Text>{record.message}</Text>
        ) : (
          <Text type="secondary">{record.businessPurpose || '当前没有附加说明。'}</Text>
        ),
    },
    {
      title: '样例',
      key: 'sample',
      render: (_, record) => sampleRowPreview(record),
      width: 360,
    },
  ];

  const navigationCard = (
    <Card title="质量检核任务" className="master-data-nav-card quality-nav-card" loading={overviewLoading}>
      <Space direction="vertical" size={12} className="quality-nav-stack">
        <Search
          placeholder="搜索任务 / 任务类型"
          allowClear
          value={searchKeyword}
          onChange={(event) => setSearchKeyword(event.target.value)}
        />
        <div className="quality-nav-groups">
          {taskGroups.map((group) => (
            <div key={group.key} className="master-data-nav-section">
              <div className="master-data-nav-group-title">
                <div className="point-type-header">
                  <Text strong>{group.displayName}</Text>
                  <Text type="secondary" className="point-type-summary">
                    {group.summary}
                  </Text>
                </div>
                <Badge count={group.taskCount} color="#1677ff" />
              </div>
              <div className="master-data-nav-group-list">
                {group.tasks.length ? (
                  group.tasks.map((task) => (
                    <button
                      key={task.name}
                      type="button"
                      className={
                        task.name === selectedTaskName
                          ? 'master-data-nav-entry master-data-nav-entry-active'
                          : 'master-data-nav-entry'
                      }
                      onClick={() => {
                        setSelectedTaskName(task.name);
                      }}
                    >
                      <div className="master-data-nav-item">
                        <div className="master-data-nav-text">
                          <Text strong>{task.displayName}</Text>
                          <Text type="secondary" className="master-data-nav-note">
                            {task.enabledForExecution
                              ? task.description
                              : '展示实例，当前仅展示规则清单与报告结构。'}
                          </Text>
                        </div>
                        <div className="master-data-nav-meta">
                          {renderStatusTag(task.latestQualityStatus ?? (task.enabledForExecution ? '待执行' : 'SHOWCASE'))}
                        </div>
                      </div>
                    </button>
                  ))
                ) : (
                  <div className="point-empty-hint">
                    <Text type="secondary">当前筛选下没有任务。</Text>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      </Space>
    </Card>
  );

  const reportExample = selectedTaskDetail?.reportExample ?? null;
  const managementSummary = selectedTaskDetail?.managementSummary ?? selectedTask?.managementSummary ?? null;

  return (
    <>
      <PageContainer
        ghost
        title="质量检核"
        subTitle="围绕规则清单、任务治理、批次结论和报告样例，回看质量检核成果与过程"
        content={
          <div className="page-header-content">
            <div className="page-header-description">
              页面直接读取 <Text strong>point_quality YAML 配置、log_batch、log_quality_batch_result</Text>
              和既有 markdown 报告；可执行任务展示真实批次，展示实例任务只展示规则结构和报告版式。
            </div>
            <div className="page-stat-strip quality-stat-strip">
              <div className="page-stat-item">
                <Text type="secondary" className="page-stat-label">
                  任务类型
                </Text>
                <Text className="page-stat-value">{overview?.pageStats.taskTypes ?? 0} 类</Text>
              </div>
              <div className="page-stat-item">
                <Text type="secondary" className="page-stat-label">
                  可执行任务
                </Text>
                <Text className="page-stat-value">{overview?.pageStats.executableTaskCount ?? 0} 个</Text>
              </div>
              <div className="page-stat-item">
                <Text type="secondary" className="page-stat-label">
                  近期风险批次
                </Text>
                <Text className="page-stat-value">{overview?.pageStats.recentRiskBatchCount ?? 0} 次</Text>
              </div>
              <div className="page-stat-item">
                <Text type="secondary" className="page-stat-label">
                  报告样例
                </Text>
                <Text className="page-stat-value">{overview?.pageStats.reportSampleCount ?? 0} 份</Text>
              </div>
            </div>
            <div className={overview?.pageStats.latestBatch ? 'page-status-strip page-status-strip-success' : 'page-status-strip'}>
              <Space size={12} wrap>
                {renderStatusTag(overview?.pageStats.latestBatch?.qualityStatus ?? '只读驾驶舱')}
                <Text strong>
                  {overview?.pageStats.latestBatch
                    ? `最近批次 ${overview.pageStats.latestBatch.batchId}`
                    : '当前尚无结构化质量批次，页面会自动回退到 legacy markdown 样例。'}
                </Text>
                <Text type="secondary" className="page-status-note">
                  {overview?.pageStats.latestBatch
                    ? `${overview.pageStats.latestBatch.taskDisplayName ?? overview.pageStats.latestBatch.taskName} 的最新结论已可下钻。`
                    : '当没有结构化批次时，可执行任务会优先展示 legacy report，展示实例任务则展示模板结构。'}
                </Text>
              </Space>
            </div>
          </div>
        }
      >
        {overviewError ? <Alert type="error" showIcon message={overviewError} className="read-only-alert" /> : null}
        {!screens.lg ? <div className="mobile-navigation">{navigationCard}</div> : null}

        <div className="master-data-shell quality-shell">
          {screens.lg ? (
            <div className="master-data-side">
              <Affix offsetTop={88}>{navigationCard}</Affix>
            </div>
          ) : null}

          <div className="master-data-main indicator-main">
            <Card title="当前任务摘要" className="content-card" loading={selectedTaskName ? detailLoadingMap[selectedTaskName] && !selectedTaskDetail : false}>
              {selectedTaskName && detailErrorMap[selectedTaskName] ? (
                <Alert type="error" showIcon message={detailErrorMap[selectedTaskName]} />
              ) : selectedTask ? (
                <Space direction="vertical" size={18} className="indicator-panel-stack">
                  <Descriptions
                    size="small"
                    column={screens.xl ? 3 : screens.md ? 2 : 1}
                    items={[
                      { key: 'displayName', label: '任务名称', children: selectedTask.displayName },
                      { key: 'name', label: '任务标识', children: <Text code>{selectedTask.name}</Text> },
                      { key: 'taskType', label: '任务类型', children: <Tag>{selectedTask.taskTypeLabel ?? selectedTask.taskType ?? '-'}</Tag> },
                      { key: 'ruleCount', label: '规则条数', children: `${selectedTask.ruleCount} 条` },
                      {
                        key: 'mode',
                        label: '执行模式',
                        children: selectedTask.enabledForExecution ? '真实批次 / 报告' : '展示实例 / 模板结构',
                      },
                      {
                        key: 'latest',
                        label: '最近状态',
                        children: renderStatusTag(selectedTask.latestQualityStatus ?? (selectedTask.enabledForExecution ? '待执行' : 'SHOWCASE')),
                      },
                    ]}
                  />
                  <Paragraph type="secondary" className="quality-summary-copy">
                    {selectedTask.decisionSummary}
                  </Paragraph>
                  {managementSummary ? (
                    <Alert
                      type={
                        managementSummary.status === 'ERROR'
                          ? 'error'
                          : managementSummary.status === 'WARN'
                            ? 'warning'
                            : 'info'
                      }
                      showIcon
                      message={managementSummary.headline}
                      description={managementSummary.recommendation}
                    />
                  ) : (
                    <Alert
                      type="info"
                      showIcon
                      message={selectedTask.enabledForExecution ? '当前任务还没有可展示的报告样例。' : '当前任务为展示实例。'}
                      description={
                        selectedTask.enabledForExecution
                          ? '执行一次对应 CLI 任务后，这里会展示结构化批次结论；在此之前优先回退到 legacy markdown。'
                          : '页面会展示规则清单和报告结构，但不会展示真实执行结果。'
                      }
                    />
                  )}
                  {reportExample ? renderCountStrip(reportExample.counts) : renderCountStrip(null)}
                </Space>
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前没有可展示的质量检核任务。" />
              )}
            </Card>

            <Card title="任务工作区" className="content-card">
              {selectedTask ? (
                <Tabs
                  items={[
                    {
                      key: 'batches',
                      label: (
                        <Space size={6}>
                          <OrderedListOutlined />
                          <span>批次记录</span>
                        </Space>
                      ),
                      children: selectedTaskDetail?.recentBatches.length ? (
                        <Table
                          rowKey="batchId"
                          columns={recentBatchColumns}
                          dataSource={selectedTaskDetail.recentBatches}
                          pagination={false}
                          size="middle"
                          scroll={{ x: 1160, y: batchTableScrollY }}
                        />
                      ) : (
                        <Empty
                          image={Empty.PRESENTED_IMAGE_SIMPLE}
                          description={
                            selectedTask.enabledForExecution
                              ? '当前任务还没有结构化批次记录。'
                              : '展示实例任务不产生真实批次记录。'
                          }
                        />
                      ),
                    },
                    {
                      key: 'rules',
                      label: (
                        <Space size={6}>
                          <ProfileOutlined />
                          <span>规则清单</span>
                        </Space>
                      ),
                      children: (
                        <Table
                          rowKey="id"
                          columns={ruleColumns}
                          dataSource={selectedTaskDetail?.rules ?? []}
                          pagination={false}
                          size="middle"
                          scroll={{ x: 1220, y: ruleTableScrollY }}
                          locale={{ emptyText: '当前任务没有规则清单。' }}
                        />
                      ),
                    },
                    {
                      key: 'report',
                      label: (
                        <Space size={6}>
                          <ReadOutlined />
                          <span>报告样例</span>
                        </Space>
                      ),
                      children: reportExample ? (
                        <Space direction="vertical" size={16} className="indicator-panel-stack">
                          <div className="indicator-inline-summary">
                            <Space size={8} wrap>
                              {renderStatusTag(reportExample.status)}
                              <Text strong>{reportExample.managementSummary.headline}</Text>
                            </Space>
                            <Text type="secondary">{reportExample.managementSummary.recommendation}</Text>
                            <Text type="secondary">
                              {reportExample.generatedAt
                                ? `生成时间：${reportExample.generatedAt}`
                                : `来源：${reportExample.managementSummary.source}`}
                            </Text>
                          </div>
                          {renderCountStrip(reportExample.counts)}
                          <Table
                            rowKey="layer"
                            columns={[
                              { title: 'Layer', dataIndex: 'layer', key: 'layer', width: 88, render: (value) => <Tag>{value}</Tag> },
                              { title: '规则数', dataIndex: 'ruleCount', key: 'ruleCount', width: 100 },
                              { title: 'ERROR', dataIndex: 'errorRuleCount', key: 'errorRuleCount', width: 100 },
                              { title: 'WARN', dataIndex: 'warnRuleCount', key: 'warnRuleCount', width: 100 },
                              { title: 'PASS', dataIndex: 'passRuleCount', key: 'passRuleCount', width: 100 },
                            ]}
                            dataSource={reportExample.layerSummary}
                            pagination={false}
                            size="small"
                          />
                          <Table
                            rowKey="ruleId"
                            columns={reportRuleColumns}
                            dataSource={reportExample.rules}
                            pagination={false}
                            size="middle"
                            scroll={{ x: 1280, y: ruleTableScrollY }}
                          />
                          {reportExample.rawMarkdown ? (
                            <Card size="small" title="原始 Markdown">
                              <pre className="quality-markdown-preview">{reportExample.rawMarkdown}</pre>
                            </Card>
                          ) : null}
                        </Space>
                      ) : (
                        <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前没有可展示的报告样例。" />
                      ),
                    },
                  ]}
                />
              ) : (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="请先从左侧选择一个质量检核任务。" />
              )}
            </Card>
          </div>
        </div>
      </PageContainer>

      <Drawer
        title={selectedBatchDetail ? `${selectedBatchDetail.batch.batchId} 批次详情` : '批次详情'}
        open={showBatchDrawer}
        width={screens.xxl ? 1320 : screens.xl ? 1180 : screens.lg ? 980 : '100vw'}
        onClose={() => setShowBatchDrawer(false)}
      >
        {selectedBatchLoading ? (
          <Card loading className="content-card" />
        ) : selectedBatchError ? (
          <Alert type="error" showIcon message={selectedBatchError} />
        ) : selectedBatchDetail ? (
          <Space direction="vertical" size={16} className="drawer-body">
            <Alert
              type={selectedBatchDetail.batch.qualityStatus === 'ERROR' ? 'error' : selectedBatchDetail.batch.qualityStatus === 'WARN' ? 'warning' : 'info'}
              showIcon
              message={selectedBatchDetail.managementSummary?.headline ?? '批次详情'}
              description={selectedBatchDetail.managementSummary?.recommendation}
            />
            <Descriptions
              bordered
              size="small"
              column={screens.lg ? 4 : 2}
              items={[
                { key: 'task', label: '任务', children: selectedBatchDetail.task.displayName },
                { key: 'taskType', label: '任务类型', children: selectedBatchDetail.task.taskTypeLabel ?? '-' },
                { key: 'runStatus', label: '运行状态', children: renderStatusTag(selectedBatchDetail.batch.runStatus) },
                { key: 'qualityStatus', label: '质量结论', children: renderStatusTag(selectedBatchDetail.batch.qualityStatus) },
                { key: 'startedAt', label: '开始时间', children: selectedBatchDetail.batch.startedAt ?? '-' },
                { key: 'finishedAt', label: '结束时间', children: selectedBatchDetail.batch.finishedAt ?? '-' },
                { key: 'ruleCount', label: '规则条数', children: selectedBatchDetail.batch.ruleCount },
                { key: 'hitRowCount', label: '命中行数', children: selectedBatchDetail.batch.hitRowCount },
              ]}
            />
            <Table
              rowKey="layer"
              columns={[
                { title: 'Layer', dataIndex: 'layer', key: 'layer', width: 88, render: (value) => <Tag>{value}</Tag> },
                { title: '规则数', dataIndex: 'ruleCount', key: 'ruleCount', width: 100 },
                { title: 'ERROR', dataIndex: 'errorRuleCount', key: 'errorRuleCount', width: 100 },
                { title: 'WARN', dataIndex: 'warnRuleCount', key: 'warnRuleCount', width: 100 },
                { title: 'PASS', dataIndex: 'passRuleCount', key: 'passRuleCount', width: 100 },
              ]}
              dataSource={selectedBatchDetail.engineerDetails.layerSummary}
              pagination={false}
              size="small"
            />
            <Table
              rowKey="ruleId"
              columns={reportRuleColumns}
              dataSource={selectedBatchDetail.engineerDetails.rules}
              pagination={false}
              size="middle"
              scroll={{ x: 1280, y: Math.max(360, viewportHeight - 340) }}
            />
            {selectedBatchDetail.rawReportMarkdown ? (
              <Card size="small" title="原始 Markdown">
                <pre className="quality-markdown-preview">{selectedBatchDetail.rawReportMarkdown}</pre>
              </Card>
            ) : null}
          </Space>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="当前没有可展示的批次详情。" />
        )}
      </Drawer>
    </>
  );
}

export default QualityCheckPage;
