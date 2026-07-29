import apiClient from './client'

export async function splitVideos(experimentId: number, rawVideoPaths: string[]) {
  const { data } = await apiClient.post('/pipelines/split', { experiment_id: experimentId, raw_video_paths: rawVideoPaths })
  return data
}

export async function trackMice(experimentId: number, mouseIds?: number[]) {
  const { data } = await apiClient.post('/pipelines/track', { experiment_id: experimentId, mouse_ids: mouseIds })
  return data
}

export async function analyzeExperiment(experimentId: number, params?: Record<string, any>) {
  const { data } = await apiClient.post('/pipelines/analyze', { experiment_id: experimentId, params: params || {} })
  return data
}

export async function aggregateResults(experimentIds: number[], filters?: Record<string, any>) {
  const { data } = await apiClient.post('/pipelines/aggregate', { experiment_ids: experimentIds, filters: filters || {} })
  return data
}

export async function exportResults(experimentIds: number[], format = 'wide', outputPath = '') {
  const { data } = await apiClient.post('/pipelines/export', { experiment_ids: experimentIds, format, output_path: outputPath })
  return data
}

export async function downloadResults(
  experimentIds: number[],
  format: 'wide' | 'tidy',
  mouseIds: number[] = [],
) {
  const response = await apiClient.post('/pipelines/export/download', {
    experiment_ids: experimentIds,
    format,
    output_path: '',
    mouse_ids: mouseIds,
  }, { responseType: 'blob' })
  return response.data as Blob
}

export async function runPipeline(experimentId: number, rawVideoPaths: string[]): Promise<any> {
  const { data } = await apiClient.post(`/pipelines/run?experiment_id=${experimentId}`, rawVideoPaths)
  return data
}
