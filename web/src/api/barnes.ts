import apiClient from './client'

export interface BarnesVideoRow {
  id: string
  source_path: string
  file_name: string
  mouse_label: string
  mouse_id?: number | null
  recorded_date: string | null
  phase: 'training' | 'probe'
  day_index: number
  trial_index: number | null
  trial_in_day: number | null
  recognition_status: 'recognized' | 'needs_confirmation' | 'confirmed'
  fps?: number | null
  frame_count?: number | null
  width?: number | null
  height?: number | null
  duration_sec?: number | null
}

export interface BarnesHole {
  number: number
  cx: number
  cy: number
  radius: number
}

export async function previewBarnesImport(experimentId: number, paths: string[]) {
  const { data } = await apiClient.post(`/barnes/experiments/${experimentId}/import/preview`, {
    paths,
    inspect_video: true,
  })
  return data as { rows: BarnesVideoRow[]; summary: Record<string, number> }
}

export async function confirmBarnesImport(
  experimentId: number,
  projectId: number,
  rows: BarnesVideoRow[],
) {
  const { data } = await apiClient.post(`/barnes/experiments/${experimentId}/import/confirm`, {
    project_id: projectId,
    rows,
    ingestion_strategy: 'auto',
    materialize: true,
  })
  return data
}

export async function getBarnesWorkflow(experimentId: number) {
  const { data } = await apiClient.get(`/barnes/experiments/${experimentId}`)
  return data
}

export async function saveBarnesCalibration(
  experimentId: number,
  mouseLabel: string,
  targetHole: number,
  holes: BarnesHole[],
  videoOverrides: Record<string, Record<string, unknown>> = {},
  options: {
    arena?: Record<string, number>
    pixel2cm?: number
    saveAsDefault?: boolean
    canvasSize?: Record<string, number>
    scaleLine?: Record<string, number>
  } = {},
) {
  const { data } = await apiClient.put(
    `/barnes/experiments/${experimentId}/calibrations/${encodeURIComponent(mouseLabel)}`,
    {
      target_hole: targetHole,
      holes,
      arena: options.arena || { cx: 640, cy: 480, radius: 350 },
      pixel2cm: options.pixel2cm || 0.16,
      max_duration_sec: 300,
      start_rule: 'cover_removed',
      end_rule: 'whole_body_in_escape_box',
      video_overrides: videoOverrides,
      save_as_default: options.saveAsDefault || false,
      canvas_size: options.canvasSize || {},
      scale_line: options.scaleLine || {},
    },
  )
  return data
}

export async function analyzeBarnes(
  experimentId: number,
  mouseLabel: string,
  trackingCsvPath: string,
  mouseId?: number | null,
  videoId?: string,
) {
  const { data } = await apiClient.post(`/barnes/experiments/${experimentId}/analyze`, {
    mouse_label: mouseLabel,
    mouse_id: mouseId || null,
    video_id: videoId || null,
    tracking_csv_path: trackingCsvPath,
    params: {},
  })
  return data
}

export async function resolveBarnesReview(
  experimentId: number,
  eventId: string,
  action: 'confirm' | 'adjust' | 'not_escaped',
  correctedTimeSec?: number,
) {
  const { data } = await apiClient.post(
    `/barnes/experiments/${experimentId}/reviews/${eventId}`,
    { action, corrected_time_sec: correctedTimeSec ?? null, note: '界面人工复核' },
  )
  return data
}

export async function getBarnesResults(experimentId: number) {
  const { data } = await apiClient.get(`/barnes/experiments/${experimentId}/results`)
  return data
}
