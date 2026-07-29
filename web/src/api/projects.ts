import apiClient from './client'

export interface Project {
  id: number
  org_id: number
  name: string
  description: string
  created_at: string
  mouse_count: number
  experiment_count: number
}

export async function listProjects(): Promise<Project[]> {
  const { data } = await apiClient.get('/projects')
  return data
}

export async function createProject(name: string, desc = ''): Promise<Project> {
  const { data } = await apiClient.post('/projects', { name, description: desc })
  return data
}

export async function deleteProject(id: number): Promise<void> {
  await apiClient.delete(`/projects/${id}`)
}
