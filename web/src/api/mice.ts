import apiClient from './client'

export interface Mouse {
  id: number
  project_id: number
  mouse_id: string
  ear_tag: string
  strain_name: string
  sex: string
  genotype: string
  birth_date: string | null
  wean_date: string | null
  cage_id: string
  sire_id: number | null
  dam_id: number | null
  status: string
  extra_data: Record<string, unknown>
  created_at: string
  life_events?: LifeEvent[]
}

export interface LifeEvent {
  id: number
  event_date: string
  event_type: string
  detail: string
}

export interface MouseExperimentRecord {
  id: number
  experiment_id: number
  project_id: number
  mouse_db_id: number
  mouse_id: string
  experiment_name: string
  paradigm: string
  performed_at: string | null
  repeat_number: number
  age_days: number | null
  age_weeks: number | null
  status: string
  notes: string
  params: Record<string, unknown>
  extra_data: Record<string, unknown>
  has_video: boolean
  has_result: boolean
  batch_mouse_count: number
  created_at: string
}

export interface MouseExperimentRecordInput {
  name: string
  paradigm: string
  performed_at: string
  repeat_number?: number
  status?: string
  notes?: string
  params?: Record<string, unknown>
  extra_data?: Record<string, unknown>
}

export interface ExperimentDatabaseGroup {
  mouse_id: number
  mouse_label: string
  paradigm: string
  record_count: number
  analyzed_record_count: number
  records: Array<{
    id: number
    experiment_id: number
    experiment_name: string
    repeat_number: number
    performed_at: string | null
    status: string
    has_result: boolean
    analysis_result_id: number | null
    analysis_revision: number | null
    metrics: Record<string, number>
  }>
  consistency: Array<{
    metric_key: string
    count: number
    mean: number
    median: number
    sd: number
    minimum: number
    maximum: number
    cv_percent: number | null
    change: number
    values: Array<{ record_id: number; value: number }>
  }>
  selection: {
    id?: number
    record_semantics: 'replicate' | 'retest' | 'longitudinal' | 'protocol'
    aggregation_method: 'all_sessions' | 'latest' | 'specific' | 'mean' | 'median' | 'trimmed_mean' | 'manual_mean'
    included_record_ids: number[]
    excluded_record_ids: number[]
    source_analysis_ids: number[]
    aggregated_metrics: Record<string, number>
    status: 'ready' | 'needs_curation' | 'stale'
    notes: string
    automatic: boolean
    stale: boolean
  }
}

export async function listMice(projectId: number, filters?: { genotype?: string; sex?: string; status?: string }): Promise<Mouse[]> {
  const { data } = await apiClient.get('/mice', { params: { project_id: projectId, ...filters } })
  return data
}

export async function createMouse(projectId: number, mouse: Partial<Mouse>): Promise<Mouse> {
  const { data } = await apiClient.post(`/mice?project_id=${projectId}`, mouse)
  return data
}

export async function updateMouse(id: number, updates: Partial<Mouse>): Promise<Mouse> {
  const { data } = await apiClient.patch(`/mice/${id}`, updates)
  return data
}

export async function batchUpdate(mouseIds: number[], updates: Record<string, string>): Promise<void> {
  await apiClient.post('/mice/batch', { mouse_ids: mouseIds, updates })
}

export async function addLifeEvent(
  mouseId: number,
  event: { event_date: string; event_type: string; detail?: string },
): Promise<LifeEvent> {
  const { data } = await apiClient.post(`/mice/${mouseId}/life-events`, event)
  return data
}

export async function batchAddLifeEvent(
  mouseIds: number[],
  event: { event_date: string; event_type: string; detail?: string },
) {
  const { data } = await apiClient.post('/mice/batch/life-events', {
    mouse_ids: mouseIds,
    ...event,
  })
  return data
}

export async function deleteMouse(mouseId: number): Promise<void> {
  await apiClient.delete(`/mice/${mouseId}`)
}

export async function importMice(projectId: number, rows: Partial<Mouse>[]) {
  const { data } = await apiClient.post('/mice/import', { project_id: projectId, rows })
  return data
}

export async function exportMice(projectId: number) {
  const { data } = await apiClient.get('/mice/export', { params: { project_id: projectId } })
  return data as { columns: string[]; rows: Record<string, unknown>[] }
}

export async function listMouseExperiments(mouseId: number): Promise<MouseExperimentRecord[]> {
  const { data } = await apiClient.get(`/mice/${mouseId}/experiments`)
  return data
}

export async function createMouseExperiment(
  mouseId: number,
  record: MouseExperimentRecordInput,
): Promise<MouseExperimentRecord> {
  const { data } = await apiClient.post(`/mice/${mouseId}/experiments`, record)
  return data
}

export async function updateMouseExperiment(
  mouseId: number,
  recordId: number,
  updates: Partial<Pick<
    MouseExperimentRecordInput,
    'performed_at' | 'repeat_number' | 'status' | 'notes' | 'params' | 'extra_data'
  >> & { experiment_name?: string; paradigm?: string },
): Promise<MouseExperimentRecord> {
  const { data } = await apiClient.patch(
    `/mice/${mouseId}/experiments/${recordId}`,
    updates,
  )
  return data
}

export async function deleteMouseExperiment(
  mouseId: number,
  recordId: number,
): Promise<void> {
  await apiClient.delete(`/mice/${mouseId}/experiments/${recordId}`)
}

export async function getMouseExperimentDatabase(
  mouseId: number,
): Promise<ExperimentDatabaseGroup[]> {
  const { data } = await apiClient.get(`/mice/${mouseId}/experiment-database`)
  return data
}

export async function saveMouseResultSelection(
  mouseId: number,
  paradigm: string,
  input: {
    record_semantics: ExperimentDatabaseGroup['selection']['record_semantics']
    aggregation_method: ExperimentDatabaseGroup['selection']['aggregation_method']
    included_record_ids: number[]
    excluded_record_ids?: number[]
    notes?: string
  },
): Promise<ExperimentDatabaseGroup> {
  const { data } = await apiClient.put(
    `/mice/${mouseId}/experiment-database/${paradigm}/selection`,
    input,
  )
  return data
}
