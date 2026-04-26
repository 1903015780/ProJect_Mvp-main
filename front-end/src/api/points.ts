export type PointTypeKey = 'YC' | 'YX' | 'YK' | 'YM';
export type PointFieldFilter = '全部字段' | '关键字段' | '当前有值';

export interface PointsPageStats {
  pointTypes: number;
  pointCount: number;
  confirmedCount: number;
  evidenceCount: number;
  indicatorCount: number;
  rawValueCount: number;
  qualityResultCount: number;
  latestBatch: string | null;
}

export interface PointTypeDefinition {
  key: PointTypeKey;
  label: string;
  summary: string;
  statusNote: string;
  recordCount: number;
}

export interface PointRecord {
  pointId: string;
  displayName: string | null;
  listName: string;
  samplePointId: string | null;
  sampleIdLabel: string | null;
  sampleMatched: boolean;
  stationDisplayName: string | null;
  dispatchDisplayName: string | null;
  tradingDisplayName: string | null;
  stationCode: string;
  pointNameStd: string | null;
  rawName: string | null;
  pointType: PointTypeKey;
  pointTypeLabel: string;
  rtPointId: string | null;
  indicatorCode: string | null;
  pointRole: string | null;
  mappingStatus: 'CONFIRMED' | 'PENDING' | 'UNMATCHED' | string | null;
  mdEntityType: string | null;
  mdCode: string | null;
  equipId: string | null;
  equipType: string | null;
  histTable: string | null;
  histField: string | null;
  unit: string | null;
  sampleFreq: string | null;
  valueMin: number | null;
  valueMax: number | null;
  sourceSystem: string | null;
  formulaNote: string | null;
  deviceName: string | null;
  signalName: string | null;
  rdfId: string | null;
  localPointNo: string | null;
  bayName: string | null;
  isVerified: boolean | null;
  batchId: string;
}

export interface PointBusinessOverview {
  displayName: string | null;
  standardPointDisplayId: string | null;
  samplePointId: string | null;
  sampleIdLabel: string | null;
  pointTypeLabel: string;
  stationDisplayName: string | null;
  indicatorCode: string | null;
  pointRole: string | null;
  pointId: string;
  historyStatus: string;
  historyRange: string | null;
  realtimeReadiness: string;
}

export interface PointRelationDisplay {
  stationDisplayName: string | null;
  dispatchDisplayName: string | null;
  tradingDisplayName: string | null;
  objectTypeLabel: string | null;
}

export interface PointRealtimeReadiness {
  statusLabel: string;
  mappingStatus: string | null;
  hasRtPointId: boolean;
  qualityStatus: string;
  lastQualityTs: string | null;
}

export interface PointSampleFieldRow {
  key: string;
  fieldName: string;
  label: string;
  value: string | null;
  hasValue: boolean;
  isKeyField: boolean;
  sourceNote: string;
  sampleFileName: string;
  sampleMatched: boolean;
}

export interface PointEvidence {
  pointId: string;
  layer: string;
  sourceFile: string;
  sourceSheet: string | null;
  matchMethod: string | null;
  matchField: string | null;
  matchValue: string | null;
  note: string | null;
  verdict: string | null;
  confidence: string | null;
}

export interface PointIndicatorBinding {
  indicatorCode: string;
  indicatorName: string;
  indicatorCategory: string | null;
  unit: string | null;
  sampleFreq: string | null;
  status: string | null;
  formulaDesc: string | null;
  versionNo: string | null;
  bindingCount: number;
}

export interface PointTimeSeriesState {
  rawValueCount: number;
  qualityResultCount: number;
  lastRawTs: string | null;
  lastQualityTs: string | null;
  latestRawBatch: string | null;
  latestQualityBatch: string | null;
  rawStatus: string;
  qualityStatus: string;
}

export interface PointHistorySummary {
  rowCount: number;
  minTs: string | null;
  maxTs: string | null;
  latestCreatedAt: string | null;
  latestTs: string | null;
  latestValue: number | null;
  latestUnit: string | null;
}

export interface PointTechnicalMapping {
  stationCode: string;
  mdEntityType: string | null;
  mdCode: string | null;
  pointNameStd: string | null;
  rawName: string | null;
  histTable: string | null;
  histField: string | null;
  rtPointId: string | null;
  sourceSystem: string | null;
  deviceName: string | null;
  signalName: string | null;
  rdfId: string | null;
  localPointNo: string | null;
  bayName: string | null;
}

export interface PointHistoryRow {
  id: string;
  ts: string;
  value: number | null;
  unit: string | null;
  qualityFlag: string | null;
  batchId: string;
  histTable: string | null;
  histField: string | null;
  dataSource: string | null;
  createdAt: string | null;
}

export interface PointsOverviewResponse {
  pageStats: PointsPageStats;
  types: PointTypeDefinition[];
  points: PointRecord[];
}

export interface PointDetailResponse {
  point: PointRecord;
  businessOverview: PointBusinessOverview;
  relationDisplay: PointRelationDisplay;
  realtimeReadiness: PointRealtimeReadiness;
  sampleFieldRows: PointSampleFieldRow[];
  technicalMapping: PointTechnicalMapping;
  evidence: PointEvidence[];
  indicatorBinding: PointIndicatorBinding | null;
  timeSeriesState: PointTimeSeriesState;
  historySummary: PointHistorySummary;
  historyRows: PointHistoryRow[];
}

export const pointFieldFilterOptions: PointFieldFilter[] = ['全部字段', '关键字段', '当前有值'];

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

export function getPointsOverview() {
  return readJson<PointsOverviewResponse>('/api/points/overview');
}

export function getPointDetail(pointId: string) {
  return readJson<PointDetailResponse>(`/api/points/detail?pointId=${encodeURIComponent(pointId)}`);
}
