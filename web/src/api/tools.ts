import apiClient from './client'

export interface ToolRegistry {
  [stepType: string]: string[]
}

export async function listTools(): Promise<ToolRegistry> {
  const { data } = await apiClient.get('/tools')
  return data
}
