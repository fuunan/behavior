import apiClient from './client'

export interface BarnesMlDataset {
  id: number
  experiment_id: number
  experiment_record_id: number
  status: 'draft' | 'frozen' | 'abandoned'
  source_observation_unit_ids: number[]
  samples: Array<{ id: number; observation_unit_id: number; frame_index: number }>
  annotations: BarnesMlAnnotation[]
  [key: string]: unknown
}

export interface BarnesMlAnnotation {
  id: number
  dataset_id: number
  observation_unit_id: number
  status: 'suggested' | 'confirmed' | 'rejected'
  suggestion: Record<string, unknown>
  payload: Record<string, unknown>
  artifact_id?: number | null
  [key: string]: unknown
}

export async function getBarnesMlContract(experimentId: number) {
  const { data } = await apiClient.get(`/barnes/experiments/${experimentId}/ml/contract`)
  return data
}

export async function createBarnesMlDataset(
  experimentId: number,
  name: string,
  observationUnitIds: number[],
  metadata: Record<string, unknown> = {},
) {
  const { data } = await apiClient.post(`/barnes/experiments/${experimentId}/ml/datasets`, {
    name,
    observation_unit_ids: observationUnitIds,
    metadata,
  })
  return data as BarnesMlDataset
}

export async function getBarnesMlDataset(experimentId: number, datasetId: number) {
  const { data } = await apiClient.get(`/barnes/experiments/${experimentId}/ml/datasets/${datasetId}`)
  return data as BarnesMlDataset
}

export async function suggestBarnesMlCalibration(experimentId: number, datasetId: number) {
  const { data } = await apiClient.post(
    `/barnes/experiments/${experimentId}/ml/datasets/${datasetId}/suggestions`,
    {},
  )
  return data as BarnesMlDataset
}

export async function freezeBarnesMlDataset(experimentId: number, datasetId: number) {
  const { data } = await apiClient.post(`/barnes/experiments/${experimentId}/ml/datasets/${datasetId}/freeze`)
  return data as BarnesMlDataset
}

export async function confirmBarnesMlAnnotation(
  experimentId: number,
  annotationId: number,
  calibration: Record<string, unknown>,
  note = '界面人工确认 Barnes 标定建议',
) {
  const { data } = await apiClient.post(
    `/barnes/experiments/${experimentId}/ml/annotations/${annotationId}/confirm`,
    { calibration, note },
  )
  return data as BarnesMlAnnotation
}

export async function trainBarnesMlModel(experimentId: number, datasetId: number, versionLabel: string) {
  const { data } = await apiClient.post(`/barnes/experiments/${experimentId}/ml/models/train`, {
    dataset_id: datasetId,
    version_label: versionLabel,
  })
  return data
}

export async function getBarnesMlJob(experimentId: number, jobId: number) {
  const { data } = await apiClient.get(`/barnes/experiments/${experimentId}/ml/jobs/${jobId}`)
  return data
}
