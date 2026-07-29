import apiClient from './client'

export interface PipelineStep {
  type: string
  tool: string
  params: Record<string, any>
  order: number
}

export interface PipelineConfig {
  id: number
  name: string
  description: string
  paradigm: string | null
  steps: PipelineStep[]
  is_default: number
}

export async function listConfigs(paradigm?: string): Promise<PipelineConfig[]> {
  const { data } = await apiClient.get('/pipeline-configs', {
    params: paradigm ? { paradigm } : {}
  })
  return data
}

export async function getConfig(id: number): Promise<PipelineConfig> {
  const { data } = await apiClient.get(`/pipeline-configs/${id}`)
  return data
}
