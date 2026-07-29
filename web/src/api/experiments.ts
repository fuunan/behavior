import apiClient from './client'
import type { Mouse, MouseExperimentRecord } from './mice'

export interface Experiment {
  id: number
  project_id: number
  name: string
  paradigm: string
  experiment_date: string | null
  status: string
  params: Record<string, any>
  created_at: string
  mouse_count: number
}

export async function listExperiments(projectId: number): Promise<Experiment[]> {
  const { data } = await apiClient.get('/experiments', { params: { project_id: projectId } })
  return data
}

export async function listProjectExperimentRecords(
  projectId: number,
): Promise<MouseExperimentRecord[]> {
  const { data } = await apiClient.get('/experiments/records', {
    params: { project_id: projectId },
  })
  return data
}

export async function createExperiment(
  projectId: number,
  name: string,
  paradigm: string,
  mouseIds: number[] = [],
  performedAt?: string,
): Promise<Experiment> {
  const { data } = await apiClient.post(`/experiments?project_id=${projectId}`, {
    name,
    paradigm,
    mouse_ids: mouseIds,
    performed_at: performedAt,
  })
  return data
}

export async function getExperiment(id: number): Promise<Experiment> {
  const { data } = await apiClient.get(`/experiments/${id}`)
  return data
}

export async function deleteExperiment(id: number): Promise<void> {
  await apiClient.delete(`/experiments/${id}`)
}

export async function listExperimentMice(id: number): Promise<Mouse[]> {
  const { data } = await apiClient.get(`/experiments/${id}/mice`)
  return data
}

export async function setExperimentMice(id: number, mouseIds: number[]): Promise<Mouse[]> {
  const { data } = await apiClient.put(`/experiments/${id}/mice`, { mouse_ids: mouseIds })
  return data
}
