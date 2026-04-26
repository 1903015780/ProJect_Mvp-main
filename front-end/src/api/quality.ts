export interface QualityManagementSummary {
  status: string;
  headline: string;
  recommendation: string;
  reportPath: string | null;
  generatedAt: string | null;
  source: string;
}

export interface QualityLayerSummary {
  layer: string;
  ruleCount: number;
  errorRuleCount: number;
  warnRuleCount: number;
  passRuleCount: number;
}

export interface QualityRuleResult {
  ruleId: string;
  ruleName: string;
  displayName: string;
  businessPurpose: string;
  decisionImpact: string;
  layer: string | null;
  severity: string;
  status: string;
  rowCount: number;
  message: string;
  sampleRows: Array<Record<string, string | number | boolean | null>>;
}

export interface QualityCounts {
  ruleCount: number;
  errorRuleCount: number;
  warnRuleCount: number;
  passRuleCount: number;
  hitRowCount: number;
}

export interface QualityReportExample {
  source: 'persisted' | 'legacy_snapshot' | 'showcase_template' | string;
  task: {
    name: string;
    displayName: string;
    taskType: string | null;
    taskTypeLabel: string | null;
  };
  batchId: string | null;
  generatedAt: string | null;
  status: string;
  counts: QualityCounts;
  managementSummary: QualityManagementSummary;
  layerSummary: QualityLayerSummary[];
  rules: QualityRuleResult[];
  rawMarkdown: string | null;
  reportPath: string | null;
}

export interface QualityTaskSummary {
  name: string;
  displayName: string;
  description: string;
  taskType: string | null;
  taskTypeLabel: string | null;
  taskTypeSummary: string | null;
  enabledForExecution: boolean;
  decisionSummary: string;
  reportMode: string;
  ruleCount: number;
  latestBatchId: string | null;
  latestStartedAt: string | null;
  latestRunStatus: string | null;
  latestQualityStatus: string | null;
  latestReportPath: string | null;
  latestReportSource: string | null;
  legacyReportAvailable: boolean;
  managementSummary: QualityManagementSummary | null;
}

export interface QualityTaskTypeSummary {
  key: string;
  displayName: string;
  summary: string;
  taskCount: number;
  executableCount: number;
  latestBatchAt: string | null;
}

export interface QualityBatchRecord {
  batchId: string;
  taskName: string;
  taskDisplayName: string | null;
  taskType: string | null;
  taskTypeLabel: string | null;
  runStatus: string;
  qualityStatus: string;
  startedAt: string | null;
  finishedAt: string | null;
  note: string | null;
  ruleCount: number;
  errorRuleCount: number;
  warnRuleCount: number;
  passRuleCount: number;
  hitRowCount: number;
  reportPath: string | null;
  createdAt: string | null;
}

export interface QualitySampleReportSummary {
  taskName: string;
  taskDisplayName: string;
  source: string;
  status: string | null;
  latestBatchId: string | null;
  reportPath: string | null;
}

export interface QualityOverviewResponse {
  pageStats: {
    taskTypes: number;
    taskCount: number;
    executableTaskCount: number;
    showcaseTaskCount: number;
    recentRiskBatchCount: number;
    reportSampleCount: number;
    latestBatch: QualityBatchRecord | null;
  };
  taskTypes: QualityTaskTypeSummary[];
  tasks: QualityTaskSummary[];
  recentBatches: QualityBatchRecord[];
  sampleReports: QualitySampleReportSummary[];
}

export interface QualityRuleDefinition {
  id: string;
  name: string;
  displayName: string;
  layer: string;
  severity: string;
  check: string;
  target: string | null;
  businessPurpose: string;
  decisionImpact: string;
}

export interface QualityTaskDetailResponse {
  task: QualityTaskSummary;
  managementSummary: QualityManagementSummary | null;
  latestBatch: QualityBatchRecord | null;
  recentBatches: QualityBatchRecord[];
  rules: QualityRuleDefinition[];
  reportExample: QualityReportExample | null;
}

export interface QualityBatchDetailResponse {
  batch: QualityBatchRecord;
  task: QualityTaskSummary;
  managementSummary: QualityManagementSummary | null;
  engineerDetails: {
    layerSummary: QualityLayerSummary[];
    rules: QualityRuleResult[];
  };
  rawReportMarkdown: string | null;
  reportPath: string | null;
  taskMeta: {
    displayName: string;
    decisionSummary: string;
  };
}

async function readJson<T>(input: RequestInfo | URL): Promise<T> {
  const response = await fetch(input);
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const detail =
      typeof payload.detail === 'string' && payload.detail.length ? ` ${payload.detail}` : '';
    throw new Error(`${payload.message ?? 'Request failed.'}${detail}`.trim());
  }

  return response.json() as Promise<T>;
}

export function getQualityOverview() {
  return readJson<QualityOverviewResponse>('/api/quality/overview');
}

export function getQualityTaskDetail(taskName: string) {
  return readJson<QualityTaskDetailResponse>(`/api/quality/task-detail?taskName=${encodeURIComponent(taskName)}`);
}

export function getQualityBatchDetail(batchId: string) {
  return readJson<QualityBatchDetailResponse>(`/api/quality/batch-detail?batchId=${encodeURIComponent(batchId)}`);
}
