export interface IndicatorPageStats {
  indicatorCount: number;
  readyCount: number;
  resultCount: number;
  lineageCount: number;
  latestBatch: IndicatorExecutionRecord | null;
}

export interface IndicatorListItem {
  indicatorCode: string;
  indicatorName: string;
  businessDomain: string | null;
  status: string | null;
  calcMode: string | null;
  bindingCount: number;
  rawValueCount: number;
  resultCount: number;
  lineageCount: number;
  latestBatchId: string | null;
  latestSuccessBatchId: string | null;
  displayStatus: string;
}

export interface IndicatorsOverviewResponse {
  pageStats: IndicatorPageStats;
  items: IndicatorListItem[];
}

export interface IndicatorBasicInfo {
  indicatorCode: string;
  indicatorName: string;
  businessDomain: string | null;
  definition: string | null;
  scope: string | null;
  formula: string | null;
  timeGranularity: string | null;
  unit: string | null;
  sourceSystem: string | null;
  updateFrequency: string | null;
  owner: string | null;
  status: string | null;
  effectiveDate: string | null;
  versionNo: string | null;
  calcMode: string | null;
  qualityGatePolicy: string | null;
}

export interface IndicatorSourceTrace {
  sourceSheet: string | null;
  sourceIndicatorName: string | null;
  samplePeriod: string | null;
  sourceFieldExample: string | null;
  sourceRecordCount: number | null;
}

export interface IndicatorDimensionGroup {
  dimensionName: string;
  valueCount: number;
  previewValues: string[];
}

export interface IndicatorBindingRow {
  bindingId: string;
  scopeType?: string | null;
  bindingKind?: string | null;
  sourceIndicatorCode?: string | null;
  sourceScopeType?: string | null;
  sourceScopeKey?: string | null;
  scopeKey: string;
  pointId: string;
  pointDisplayName: string | null;
  pointUniqueId: string | null;
  pointLabel: string;
  stationCode: string;
  stationDisplayName: string | null;
  scopeDisplayName: string | null;
  pointRole: string | null;
  histTable: string | null;
  histField: string | null;
  rtPointId: string | null;
  convertExpr: string | null;
  mappingStatus: string | null;
  sourceUnit?: string | null;
  canonicalUnit?: string | null;
}

export interface IndicatorFlowNode {
  id: string;
  label: string;
  status: 'ready' | 'empty' | 'error' | string;
  count: number;
  summary: string;
  meta: Record<string, unknown>;
}

export interface IndicatorExecutionRecord {
  batchId: string;
  runId: string;
  taskLabel: string | null;
  status: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  okCount: number | null;
  errCount: number | null;
  note: string | null;
}

export interface IndicatorBatchSummary {
  batch_id: string;
  result_count: number;
  station_count: number;
  min_ts: string | null;
  max_ts: string | null;
  unit: string | null;
  result_status: string | null;
  lineage_count: number;
}

export interface IndicatorResultRow {
  resultId: string;
  stationCode: string;
  stationDisplayName: string | null;
  scopeKey: string;
  scopeDisplayName: string | null;
  ts: string;
  value: number | null;
  unit: string | null;
  resultStatus: string | null;
  qualitySummary: string | null;
  batchId: string;
}

export interface IndicatorAllResultStats {
  resultCount: number;
  batchCount: number;
  stationCount: number;
  minTs: string | null;
  maxTs: string | null;
  unit: string | null;
}

export interface IndicatorLineageRow {
  lineageId: string;
  resultId: string;
  stationCode: string;
  stationDisplayName: string | null;
  sourceBatchId: string;
  sourcePointId: string | null;
  sourcePointDisplayName: string | null;
  sourcePointUniqueId: string | null;
  sourcePointLabel: string | null;
  sourceEntityType?: string | null;
  sourceResultId?: string | null;
  sourceIndicatorCode?: string | null;
  sourceHistTable?: string | null;
  sourceHistField?: string | null;
  sourceTs: string;
  sourceValue: number | null;
  sourceUnit: string | null;
  normalizedValue: number | null;
  role: string | null;
  transformExpr?: string | null;
  appliedFormulaFragment: string | null;
  resultTs: string;
  resultValue: number | null;
  resultUnit?: string | null;
  scopeType?: string | null;
  scopeKey?: string | null;
}

export interface IndicatorWindowInfo {
  windowStart: string;
  windowEnd: string;
  label: string;
}

export interface IndicatorLineageViewStep {
  id: string;
  label: string;
  summary: string;
}

export interface IndicatorLineageView {
  summary: {
    latestBatchId: string | null;
    resultCount: number;
    lineageCount: number;
    sourceFieldCount: number;
    sourceRowCount: number;
  };
  steps: IndicatorLineageViewStep[];
  sourceFields: IndicatorBindingRow[];
  sampleRows: IndicatorLineageRow[];
}

export interface LineageGraphNode {
  id: string;
  label: string;
  type: 'indicator' | 'formula' | 'binding' | 'point' | 'batch' | 'result';
  status: 'ready' | 'empty' | 'error' | string;
  meta: Record<string, unknown>;
}

export interface LineageGraphColumn {
  id: string;
  title: string;
  nodes: LineageGraphNode[];
}

export interface LineageGraphEdge {
  source: string;
  target: string;
  label: string;
}

export interface IndicatorLineageGraph {
  columns: LineageGraphColumn[];
  edges: LineageGraphEdge[];
  nodes: LineageGraphNode[];
}

export interface IndicatorDetailResponse {
  pageStats: {
    indicatorCount: number;
    bindingCount: number;
    rawValueCount: number;
    executionCount: number;
    resultCount: number;
    lineageCount: number;
    latestBatch: string | null;
    latestBatchStatus: string | null;
  };
  basicInfo: IndicatorBasicInfo;
  sourceTrace: IndicatorSourceTrace;
  boundSourceFieldExamples: string[];
  dimensionGroups: IndicatorDimensionGroup[];
  bindingRows: IndicatorBindingRow[];
  flowNodes: IndicatorFlowNode[];
  executionRecords: IndicatorExecutionRecord[];
  latestBatchSummary: IndicatorBatchSummary | null;
  latestBatchResults: IndicatorResultRow[];
  allResultRows: IndicatorResultRow[];
  allResultStats: IndicatorAllResultStats;
  lineageGraph: IndicatorLineageGraph;
  lineageRows: IndicatorLineageRow[];
  latestSuccessBatch: IndicatorExecutionRecord | null;
  latestExecutionBatch: IndicatorExecutionRecord | null;
  emptyStateReason: string | null;
  viewMode?: 'base' | 'derived_h1';
  windowInfo?: IndicatorWindowInfo | null;
  stationHourlyResults?: IndicatorResultRow[];
  totalHourlyResult?: IndicatorResultRow | null;
  lineageView?: IndicatorLineageView | null;
}

export interface IndicatorDemoRunResponse {
  ok: boolean;
  batchId: string;
  status: string;
  stepResults: Record<string, { status: string; detail: string }>;
  acceptance: Array<{ name: string; status: string; detail: string }>;
  reportPath: string;
  acceptanceReportPath: string | null;
}

export interface IndicatorStoredBatchResult {
  batchId: string;
  indicatorCode: string;
  taskName: string;
  status: string | null;
  resultBatchId: string | null;
  resultRowCount: number;
  resultStationCount: number;
  lineageRowCount: number;
  resultMinTs: string | null;
  resultMaxTs: string | null;
  resultUnit: string | null;
  resultStatusSummary: string | null;
  stepResults: Record<string, { status?: string; detail?: string }>;
  acceptance: Array<{ name: string; status: string; detail: string }>;
  reportPath: string | null;
  acceptanceReportPath: string | null;
}

export interface IndicatorExecutionDetailResponse {
  executionRecord: IndicatorExecutionRecord;
  storedResult: IndicatorStoredBatchResult;
  batchSummary: IndicatorBatchSummary | null;
  batchResults: IndicatorResultRow[];
  batchLineageSamples: IndicatorLineageRow[];
}

async function readJson<T>(input: RequestInfo | URL, init?: RequestInit): Promise<T> {
  const response = await fetch(input, init);
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const detail = typeof payload.detail === 'string' && payload.detail.length ? ` ${payload.detail}` : '';
    throw new Error(`${payload.message ?? 'Request failed.'}${detail}`.trim());
  }

  return response.json() as Promise<T>;
}

export function getIndicatorsOverview() {
  return readJson<IndicatorsOverviewResponse>('/api/indicators/overview');
}

export function getIndicatorDetail(indicatorCode: string) {
  return readJson<IndicatorDetailResponse>(
    `/api/indicators/detail?indicatorCode=${encodeURIComponent(indicatorCode)}`,
  );
}

export function runIndicatorDemo(indicatorCode: string) {
  return readJson<IndicatorDemoRunResponse>(
    `/api/indicators/demo-run?indicatorCode=${encodeURIComponent(indicatorCode)}`,
    {
      method: 'POST',
    },
  );
}

export function getIndicatorExecutionDetail(indicatorCode: string, batchId: string) {
  return readJson<IndicatorExecutionDetailResponse>(
    `/api/indicators/execution-detail?indicatorCode=${encodeURIComponent(indicatorCode)}&batchId=${encodeURIComponent(batchId)}`,
  );
}
