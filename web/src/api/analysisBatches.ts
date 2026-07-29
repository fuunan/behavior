import apiClient from './client'

export type RequestedBackend = 'auto' | 'cpu_opencv' | 'cuda_opencv'

export interface AnalysisJob {
  id: number
  batch_id: number
  experiment_record_id: number
  experiment_id: number
  mouse_id: number
  paradigm: string
  status: string
  progress: number
  current_stage: string
  requested_backend: RequestedBackend
  actual_backend?: string | null
  analysis_id?: string | null
}

export interface AnalysisBatch {
  id: number
  project_id: number
  name: string
  status: string
  requested_backend: RequestedBackend
  resource_profile: string
  jobs: AnalysisJob[]
}

export async function createAnalysisBatch(payload: {
  project_id: number
  record_ids: number[]
  name?: string
  requested_backend?: RequestedBackend
  resource_profile?: 'safe' | 'balanced' | 'fast'
  settings_snapshot?: Record<string, unknown>
}) {
  const response = await apiClient.post<AnalysisBatch>('/analysis-batches', payload)
  return response.data
}

export async function startAnalysisBatch(batchId: number) {
  const response = await apiClient.post<AnalysisBatch>(`/analysis-batches/${batchId}/start`)
  return response.data
}

export async function getAnalysisBatch(batchId: number) {
  const response = await apiClient.get<AnalysisBatch>(`/analysis-batches/${batchId}`)
  return response.data
}

export async function updateAnalysisJob(
  batchId: number,
  jobId: number,
  payload: Record<string, unknown>,
) {
  const response = await apiClient.patch(
    `/analysis-batches/${batchId}/jobs/${jobId}`,
    payload,
  )
  return response.data as AnalysisJob
}

export async function getComputeCapabilities() {
  const response = await apiClient.get('/analysis-batches/capabilities')
  return response.data as {
    cuda_available: boolean
    cuda_device_count: number
    recommended_backend: RequestedBackend
    supported_backends: RequestedBackend[]
    gpu_execution: string
  }
}
