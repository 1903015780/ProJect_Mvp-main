export type EntityStatus = 'READY' | 'EMPTY';
export type FieldTag = 'required' | 'relation' | 'traceability';

export interface BatchSummary {
  batch_id: string;
  run_id: string;
  status: string;
  started_at: string;
  finished_at: string;
  total_points: number;
  ok_count: number;
  err_count: number;
  note: string;
}

export interface PageStats {
  entityTables: number;
  stations: number;
  phases: number;
  equipmentRows: number;
  latestBatch: BatchSummary | null;
}

export interface MasterDataEntitySummary {
  key: string;
  entityType: string;
  shortName: string;
  fullName: string;
  targetTable: string;
  sourceSheet: string;
  hierarchy: string;
  parentStrategy: string;
  recordCount: number;
  status: EntityStatus;
  summary: string;
  lastSyncBatch: string;
}

export interface MasterDataFieldMeta {
  key: string;
  fieldName: string;
  label: string;
  dataType: string;
  nullable: boolean;
  keyType: 'PRI' | 'UNI' | null;
  defaultValue: string | null;
  sampleValue: string | number | boolean | null;
  source: string;
  description: string;
  position: number;
  tags: FieldTag[];
}

export interface MasterDataEntityDetail extends MasterDataEntitySummary {
  relationNotes: string[];
  loadRules: string[];
  validationFocus: string[];
  latestSyncNote: string;
}

export interface MasterDataDetailPreviewColumn {
  fieldName: string;
  label: string;
}

export interface MasterDataDetailPreview {
  source: 'duckdb' | 'source_sheet' | 'empty';
  sourceLabel: string;
  message: string;
  totalRows: number;
  columns: MasterDataDetailPreviewColumn[];
  rows: Array<Record<string, string | number | boolean | null>>;
}

export interface MasterDataOverviewResponse {
  pageStats: PageStats;
  entities: MasterDataEntitySummary[];
}

export interface MasterDataEntityResponse {
  entity: MasterDataEntityDetail;
  fields: MasterDataFieldMeta[];
  previewRows: Array<Record<string, string | number | boolean | null>>;
  detailPreview: MasterDataDetailPreview;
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

export function getMasterDataOverview() {
  return readJson<MasterDataOverviewResponse>('/api/master-data/overview');
}

export function getMasterDataEntity(key: string) {
  return readJson<MasterDataEntityResponse>(`/api/master-data/entity?key=${encodeURIComponent(key)}`);
}
