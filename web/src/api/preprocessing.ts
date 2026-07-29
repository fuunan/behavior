import apiClient from './client'

export interface RawRecording {
  id: number
  project_id: number
  original_path: string
  filename: string
  relative_path: string
  source_kind: 'linked' | 'uploaded' | 'library_import'
  upload_batch_id?: string | null
  acquisition_id?: number | null
  storage_key: string
  display_name: string
  captured_at?: string | null
  notes: string
  tags: string[]
  file_size: number
  checksum: string
  media_info: {
    width: number
    height: number
    fps: number
    frame_count: number
    duration_sec: number
  }
  status: string
}

export interface PreviewSample {
  time_sec: number
  brightness: number
  motion: number
}

export interface PreviewCandidate {
  time_sec: number
  reason: string
  confidence: number
  brightness_delta: number
  motion: number
}

export interface RecordingPreviewManifest {
  schema_version: string
  width: number
  height: number
  fps: number
  frame_count: number
  duration_sec: number
  sample_interval_sec: number
  brightness_threshold: number
  motion_threshold: number
  samples: PreviewSample[]
  candidates: PreviewCandidate[]
}

export interface RawLineageAssignment {
  id: number
  mouse_id: number
  mouse_label: string
  experiment_id: number
  experiment_name: string
  experiment_record_id: number
  paradigm: string
  repeat_number?: number | null
  performed_at?: string | null
  slot_key: string
  session_number?: number | null
  trial_number?: number | null
  role: string
}

export interface RawRecordingLineage {
  recording_id: number
  output_count: number
  assignment_count: number
  outputs: Array<{
    id: number
    name: string
    is_virtual: boolean
    qc_status: string
    identity: Record<string, any>
    assignments: RawLineageAssignment[]
  }>
}

export interface RawAcquisition {
  id: number
  project_id?: number | null
  name: string
  paradigm: string
  acquired_at?: string | null
  status: 'draft' | 'confirmed' | 'archived'
  notes: string
  assignment_rules: Array<Record<string, any>>
}

export interface PreprocessOutput {
  id: number
  run_id: number
  recording_id: number
  name: string
  file_path: string
  is_virtual: boolean
  transformation: Record<string, any>
  mask_path?: string | null
  media_info: Record<string, any>
  checksum: string
  qc_status: string
}

export interface AssetAssignment {
  id: number
  output_id: number
  experiment_id: number
  mouse_id: number
  experiment_record_id: number
  observation_unit_id: number
  slot_key: string
  session_number?: number | null
  trial_number?: number | null
  assignment_note?: string
  role: string
  status: string
}

export async function registerRecordings(
  projectId: number,
  paths: string[],
): Promise<RawRecording[]> {
  const { data } = await apiClient.post('/preprocessing/recordings/register', {
    project_id: projectId,
    paths,
  })
  return data
}

export async function uploadRecordingFolder(
  projectId: number | undefined,
  files: File[],
  onProgress?: (percent: number) => void,
): Promise<RawRecording[]> {
  const form = new FormData()
  if (projectId) form.append('project_id', String(projectId))
  files.forEach(file => {
    form.append('files', file, file.name)
    form.append(
      'relative_paths',
      file.webkitRelativePath || file.name,
    )
  })
  const { data } = await apiClient.post(
    '/preprocessing/recordings/upload-folder',
    form,
    {
      timeout: 0,
      onUploadProgress: event => {
        if (event.total && onProgress) {
          onProgress(Math.round(event.loaded / event.total * 100))
        }
      },
    },
  )
  return data
}

export async function listRecordings(projectId?: number): Promise<RawRecording[]> {
  const { data } = await apiClient.get('/preprocessing/recordings', {
    params: projectId ? { project_id: projectId } : {},
  })
  return data
}

export async function getRawLibraryInfo(): Promise<{
  root: string
  recording_count: number
  storage_mode: string
  originals_read_only: boolean
}> {
  const { data } = await apiClient.get('/preprocessing/recordings/library-info')
  return data
}

export async function syncRawLibrary(): Promise<RawRecording[]> {
  const { data } = await apiClient.post('/preprocessing/recordings/sync-library', null, {
    timeout: 0,
  })
  return data
}

export async function updateRawRecording(
  recordingId: number,
  request: {
    display_name?: string
    captured_at?: string | null
    notes?: string
    tags?: string[]
  },
): Promise<RawRecording> {
  const { data } = await apiClient.patch(
    `/preprocessing/recordings/${recordingId}`,
    request,
  )
  return data
}

export async function deleteRawRecording(recordingId: number): Promise<RawRecording> {
  const { data } = await apiClient.delete(
    `/preprocessing/recordings/${recordingId}`,
  )
  return data
}

export async function getRawRecordingLineage(
  recordingId: number,
): Promise<RawRecordingLineage> {
  const { data } = await apiClient.get(
    `/preprocessing/recordings/${recordingId}/lineage`,
  )
  return data
}

export async function getRecordingPreviewManifest(
  recordingId: number,
  sampleIntervalSec = 1,
): Promise<RecordingPreviewManifest> {
  const { data } = await apiClient.get(
    `/preprocessing/recordings/${recordingId}/preview-manifest`,
    { params: { sample_interval_sec: sampleIntervalSec } },
  )
  return data
}

export async function validateTimeSegments(
  durationSec: number,
  segments: Array<Record<string, unknown>>,
) {
  const { data } = await apiClient.post('/preprocessing/recipes/validate-segments', {
    duration_sec: durationSec,
    segments,
  })
  return data as {
    valid: boolean
    segments: Array<{ label: string; start_sec: number; end_sec: number }>
    errors: Array<{ index: number; message: string }>
    estimated_segment_count: number
  }
}

export async function listRawAcquisitions(
  projectId?: number,
): Promise<RawAcquisition[]> {
  const { data } = await apiClient.get('/preprocessing/acquisitions', {
    params: projectId ? { project_id: projectId } : {},
  })
  return data
}

export async function createRawAcquisition(request: {
  project_id?: number
  name: string
  paradigm: string
  acquired_at?: string
  notes?: string
  recording_ids: number[]
  assignment_rules: Array<Record<string, any>>
}): Promise<RawAcquisition> {
  const { data } = await apiClient.post('/preprocessing/acquisitions', request)
  return data
}

export async function getAcquisitionAssignmentDrafts(
  acquisitionId: number,
): Promise<Array<Record<string, any>>> {
  const { data } = await apiClient.get(
    `/preprocessing/acquisitions/${acquisitionId}/assignment-drafts`,
  )
  return data
}

export async function confirmAcquisitionAssignmentDrafts(
  acquisitionId: number,
  outputIds: number[],
): Promise<AssetAssignment[]> {
  const { data } = await apiClient.post(
    `/preprocessing/acquisitions/${acquisitionId}/assignment-drafts/confirm`,
    { output_ids: outputIds },
  )
  return data
}

export async function createPreprocessRecipe(request: {
  project_id?: number
  name: string
  materialize: boolean
  operations: Record<string, any>[]
}) {
  const { data } = await apiClient.post('/preprocessing/recipes', request)
  return data
}

export async function executePreprocessing(
  recordingId: number,
  recipeId: number,
): Promise<{ run: Record<string, any>; outputs: PreprocessOutput[] }> {
  const { data } = await apiClient.post('/preprocessing/runs', {
    recording_id: recordingId,
    recipe_id: recipeId,
  }, { timeout: 0 })
  return data
}

export async function executePreprocessingBatch(
  recordingIds: number[],
  recipeId: number,
  jobId?: string,
): Promise<{ runs: Record<string, any>[]; outputs: PreprocessOutput[] }> {
  const { data } = await apiClient.post('/preprocessing/runs/batch', {
    recording_ids: recordingIds,
    recipe_id: recipeId,
    job_id: jobId,
  }, { timeout: 0 })
  return data
}

export interface PreprocessBatchProgress {
  job_id: string
  status: 'running' | 'completed' | 'failed'
  percent: number
  completed_recordings: number
  total_recordings: number
  current_recording_id?: number | null
  current_relative_path: string
  error: string
}

export async function getPreprocessBatchProgress(
  jobId: string,
): Promise<PreprocessBatchProgress> {
  const { data } = await apiClient.get(
    `/preprocessing/runs/batch-progress/${encodeURIComponent(jobId)}`,
  )
  return data
}

export async function listPreprocessOutputs(
  projectId?: number,
): Promise<PreprocessOutput[]> {
  const { data } = await apiClient.get('/preprocessing/outputs', {
    params: projectId ? { project_id: projectId } : {},
  })
  return data
}

export async function assignPreprocessOutput(request: {
  output_id: number
  experiment_id: number
  mouse_id: number
  role: string
  slot_key: string
  phase?: string
  trial?: string
  session_number?: number
  trial_number?: number
  assignment_note?: string
}): Promise<AssetAssignment> {
  const { data } = await apiClient.post('/preprocessing/assignments', request)
  return data
}

export async function listPreprocessAssignments(
  experimentId?: number,
): Promise<AssetAssignment[]> {
  const { data } = await apiClient.get('/preprocessing/assignments', {
    params: experimentId ? { experiment_id: experimentId } : {},
  })
  return data
}

export async function deletePreprocessAssignment(assignmentId: number): Promise<void> {
  await apiClient.delete(`/preprocessing/assignments/${assignmentId}`)
}
