import apiClient from './client'

export interface InputSlotDefinition {
  key: string
  label: string
  required: boolean
  min_assets: number
  max_assets: number | null
  roles: string[]
  dimensions?: string[]
  description?: string
}

export interface InputContract {
  schema_version: string
  record_scope: string
  readiness_rule: string
  slots: InputSlotDefinition[]
}

export interface ParadigmDefinition {
  code: string
  name: string
  description: string
  calibration_scope: 'experiment' | 'subject'
  phases: string[]
  tracking_shape: 'single' | 'phased' | 'keypoints'
  tracking_defaults: {
    background_samples: number
    difference_threshold: number
    min_area_px: number
    max_area_px: number
    max_link_distance_px: number
    max_gap_frames: number
    component_merge_distance_px: number
    erosion_iterations: number
    background_method: 'mean' | 'median' | 'bright_percentile'
  }
  tracking_qc_defaults: {
    min_jump_distance_cm: number
    max_speed_cm_s: number
  }
  keypoints: string[]
  required_calibration: string[]
  default_params: Record<string, unknown>
  default_calibration: Record<string, unknown>
  metrics: string[]
  review_events: string[]
  input_contract: InputContract
}

export interface ExperimentReadiness {
  ready: boolean
  paradigm: string
  experiment_id: number
  mouse_id: number
  contract: InputContract
  missing_slots: Array<{ slot_key: string; label: string; required: number; actual: number }>
  conflicts: Array<{ slot_key: string; label: string; maximum: number; actual: number }>
  resolved_assets: Record<string, number[]>
  observation_units: Array<Record<string, any>>
}

export interface WorkflowImportRow {
  id: string
  source_path: string
  file_name: string
  subject_label: string
  mouse_id?: number | null
  phase: string
  recorded_date?: string | null
  trial_index?: number | null
  recognition_status: 'recognized' | 'needs_confirmation' | 'confirmed'
  [key: string]: unknown
}

export interface DynamicTrackPoint {
  0: number
  1: number | null
  2: number | null
  3: boolean
  4?: 'normal' | 'cage_core' | 'missing' | string
}

export interface DynamicTrackPhase {
  key: string
  label: string
  fps: number
  duration_sec: number
  width: number
  height: number
  points: DynamicTrackPoint[]
  jumps: Array<{
    from_frame: number
    to_frame: number
    distance_cm?: number
    speed_cm_s?: number
  }>
  gaps: Array<{
    from_frame: number
    to_frame: number
    frame_count: number
  }>
  entries: Array<{
    type: string
    arm: 'open' | 'close'
    frame: number
    time_sec: number
    x: number
    y: number
  }>
  video_available: boolean
}

export interface DynamicTrackReview {
  schema_version: string
  analysis_id: string
  subject_label: string
  review_status: string
  phases: DynamicTrackPhase[]
}

export interface TrajectoryCorrectionInput {
  phase: string
  operation: 'invalidate_range' | 'retrack_from_anchor'
  start_frame: number
  end_frame: number
  anchor_frame?: number
  anchor_x?: number
  anchor_y?: number
  note?: string
}

export async function listParadigms(): Promise<ParadigmDefinition[]> {
  const { data } = await apiClient.get('/workflows/paradigms')
  return data
}

export async function getWorkflow(experimentId: number) {
  const { data } = await apiClient.get(`/workflows/experiments/${experimentId}`)
  return data
}

export async function previewWorkflowImport(experimentId: number, paths: string[]) {
  const { data } = await apiClient.post(`/workflows/experiments/${experimentId}/import/preview`, {
    paths,
    inspect_video: true,
  })
  return data as { rows: WorkflowImportRow[]; summary: Record<string, number> }
}

export async function confirmWorkflowImport(
  experimentId: number,
  rows: WorkflowImportRow[],
) {
  const { data } = await apiClient.post(`/workflows/experiments/${experimentId}/import/confirm`, {
    rows,
    ingestion_strategy: 'auto',
    materialize: true,
  })
  return data
}

export async function saveWorkflowCalibration(
  experimentId: number,
  scope: string,
  config: Record<string, unknown>,
  saveAsDefault = false,
) {
  const { data } = await apiClient.put(
    `/workflows/experiments/${experimentId}/calibrations/${encodeURIComponent(scope)}`,
    { config, video_overrides: {}, save_as_default: saveAsDefault },
  )
  return data
}

export async function analyzeWorkflow(
  experimentId: number,
  subjectLabel: string,
  mouseId: number | null,
  options: {
    trackingMode: 'assigned_video' | 'uploaded_csv'
    trackingData?: Array<Record<string, unknown>> | Record<string, Array<Record<string, unknown>>>
    trackingParams?: Record<string, number | string>
    analysisParams?: Record<string, number | string>
  },
) {
  const { data } = await apiClient.post(`/workflows/experiments/${experimentId}/analyze`, {
    subject_label: subjectLabel,
    mouse_id: mouseId,
    tracking_mode: options.trackingMode,
    tracking_data: options.trackingData || null,
    tracking_params: options.trackingParams || {},
    params: options.analysisParams || {},
  }, { timeout: 0 })
  return data
}

export async function recalculateThreeChamberResult(
  experimentId: number,
  analysisId: string,
  socialSide: 'left' | 'right',
) {
  const { data } = await apiClient.post(
    `/workflows/experiments/${experimentId}/analyses/${analysisId}/recalculate-three-chamber`,
    { social_side: socialSide },
  )
  return data
}

export async function applyBatchWorkflowConfiguration(input: {
  source_experiment_id: number
  target_record_ids: number[]
  apply_calibration: boolean
  tracking_params: Record<string, number | string>
  analysis_params?: Record<string, number | string>
}) {
  const { data } = await apiClient.post('/workflows/batch-configuration/apply', input)
  return data as {
    source_experiment_id: number
    target_record_count: number
    target_experiment_count: number
    calibration_applied: boolean
    analysis_plan_applied: boolean
    applied_at: string
  }
}

export async function getWorkflowResults(experimentId: number) {
  const { data } = await apiClient.get(`/workflows/experiments/${experimentId}/results`)
  return data
}

export async function getDynamicTrackReview(
  experimentId: number,
  analysisId: string,
): Promise<DynamicTrackReview> {
  const { data } = await apiClient.get(
    `/workflows/experiments/${experimentId}/analyses/${encodeURIComponent(analysisId)}/review-data`,
  )
  return data
}

export async function applyTrajectoryCorrection(
  experimentId: number,
  analysisId: string,
  input: TrajectoryCorrectionInput,
) {
  const { data } = await apiClient.post(
    `/workflows/experiments/${experimentId}/analyses/${encodeURIComponent(analysisId)}`
      + '/trajectory-corrections',
    input,
    { timeout: 0 },
  )
  return data
}

export async function getExperimentReadiness(
  experimentId: number,
  mouseId: number,
): Promise<ExperimentReadiness> {
  const { data } = await apiClient.get(
    `/workflows/experiments/${experimentId}/mice/${mouseId}/readiness`,
  )
  return data
}

export async function resolveWorkflowReview(experimentId: number, eventId: string) {
  const { data } = await apiClient.post(
    `/workflows/experiments/${experimentId}/reviews/${encodeURIComponent(eventId)}`,
    { action: 'confirm', corrected_value: null, note: '界面人工确认' },
  )
  return data
}
