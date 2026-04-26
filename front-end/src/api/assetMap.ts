export type AssetMapJumpView = 'master-data' | 'points' | 'quality-check' | 'indicator-processing';

export interface AssetMapBatchSummary {
  batchId: string;
  batchType: string;
  status: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  note: string | null;
}

export interface AssetMapPageStats {
  units: number;
  stations: number;
  phases: number;
  equipmentRows: number;
  pointsTotal: number;
  pointsConfirmed: number;
  indicatorsConfigured: number;
  dictCodes: number;
  latestSuccessfulBatch: AssetMapBatchSummary | null;
}

export interface ClosedLoopEvidence {
  stationCode: string;
  stationName: string;
  indicatorCode: string;
  indicatorLabel: string;
  latestValue: number | null;
  unit: string | null;
  ts: string | null;
  resultStatus: string | null;
  sourcePointId: string | null;
  physicalDeviceName: string | null;
  signalName: string | null;
  batchId: string | null;
}

export interface DataFlowStage {
  key: 'master' | 'point' | 'raw' | 'result';
  label: string;
  rowCount: number;
  tableCount?: number;
  status: 'READY' | 'EMPTY' | 'PARTIAL' | string;
  jumpView: AssetMapJumpView;
}

export interface AssetCategoryItem {
  key: string;
  label: string;
  recordCount: number;
  status: 'READY' | 'EMPTY' | string;
  targetTable: string;
  jumpView: AssetMapJumpView;
  jumpEntityKey?: string;
}

export interface AssetCategoryGroup {
  groupKey: 'org' | 'equipment' | 'point' | 'indicator' | 'dict';
  groupLabel: string;
  items: AssetCategoryItem[];
}

export interface RecentBatch {
  batchId: string;
  batchType: string;
  status: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  note: string | null;
}

export type AssetMapSectionKey =
  | 'pageStats'
  | 'closedLoopEvidence'
  | 'dataFlow'
  | 'assetCategories'
  | 'recentBatches';

export interface AssetMapOverviewResponse {
  pageStats: AssetMapPageStats;
  closedLoopEvidence: ClosedLoopEvidence[];
  dataFlow: DataFlowStage[];
  assetCategories: AssetCategoryGroup[];
  recentBatches: RecentBatch[];
  sectionErrors: Partial<Record<AssetMapSectionKey, string>>;
  generatedAt: string;
}

async function readJson<T>(input: RequestInfo | URL): Promise<T> {
  const response = await fetch(input);
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    const detail = typeof payload.detail === 'string' && payload.detail.length ? ` ${payload.detail}` : '';
    throw new Error(`${payload.message ?? 'Request failed.'}${detail}`.trim());
  }

  return response.json() as Promise<T>;
}

export function getAssetMapOverview() {
  return readJson<AssetMapOverviewResponse>('/api/asset-map/overview');
}
