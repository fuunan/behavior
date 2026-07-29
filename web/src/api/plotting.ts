import apiClient from './client'

export interface MetricCapability {
  key: string
  label: string
  unit: string
  publication_label?: string
  publication_unit?: string
}

export interface PlotRecipe {
  figure_mode: 'single' | 'core_panel'
  panel_metrics: string[]
  language: 'en' | 'zh'
  auto_labels: boolean
  chart_type: 'bar' | 'box' | 'line'
  metric_key: string
  group_by: string
  title: string
  x_label: string
  y_label: string
  error_type: 'SEM' | 'SD' | 'CI95'
  show_points: boolean
  show_violin: boolean
  repeat_handling: 'mouse_mean' | 'latest' | 'all_sessions'
  statistics_method:
    | 'auto' | 'none' | 'unpaired_ttest' | 'one_way_anova'
    | 'mann_whitney' | 'kruskal_wallis'
  significance_label: 'stars' | 'pvalue' | 'both'
  theme: string
  style: Record<string, any>
}

export interface ResultDataset {
  id: number
  project_id: number
  experiment_id: number | null
  name: string
  paradigm: string
  row_count: number
  rows?: Record<string, any>[]
  status: string
  provenance: Record<string, any>
  capabilities?: {
    metrics: MetricCapability[]
    core_figure_metrics: string[]
    group_fields: string[]
    chart_types: string[]
    repeat_handling_modes: string[]
    statistics_methods: string[]
    themes: string[]
    export_formats: string[]
  }
}

export interface PlotProject {
  id: number
  project_id: number
  dataset_id: number
  name: string
  recipe: PlotRecipe
  statistics: Record<string, any>
  status: string
}

export interface FigureArtifact {
  id: number
  plot_project_id: number
  artifact_type: 'figure' | 'data' | 'recipe' | 'statistics'
  format: string
  mime_type: string
  file_size: number
  checksum: string
  content_url: string
  metadata?: Record<string, any>
}

export async function createResultDataset(
  experimentIds: number[],
  name = '',
  experimentRecordIds: number[] = [],
): Promise<ResultDataset> {
  const { data } = await apiClient.post('/plotting/datasets', {
    experiment_ids: experimentIds,
    experiment_record_ids: experimentRecordIds,
    name,
  })
  return data
}

export async function createResultDatasetFromRecords(
  experimentRecordIds: number[],
  name = '',
): Promise<ResultDataset> {
  return createResultDataset([], name, experimentRecordIds)
}

export async function createCuratedResultDataset(
  projectId: number,
  paradigm: string,
  mouseIds: number[],
  name = '',
): Promise<ResultDataset> {
  const { data } = await apiClient.post('/plotting/curated-datasets', {
    project_id: projectId,
    paradigm,
    mouse_ids: mouseIds,
    name,
  })
  return data
}

export async function exportCuratedResultTable(
  projectId: number,
  paradigm: string,
  mouseIds: number[],
  format: 'long_csv' | 'wide_csv',
  name = '',
): Promise<Blob> {
  const response = await apiClient.post('/plotting/curated-exports', {
    project_id: projectId,
    paradigm,
    mouse_ids: mouseIds,
    name,
    format,
  }, { responseType: 'blob' })
  return response.data
}

export async function exportResultTable(
  experimentRecordIds: number[],
  format: 'long_csv' | 'wide_csv',
  name = '',
): Promise<Blob> {
  const response = await apiClient.post('/plotting/exports', {
    experiment_record_ids: experimentRecordIds,
    name,
    format,
  }, { responseType: 'blob' })
  return response.data
}

export async function listResultDatasets(params: {
  project_id?: number
  experiment_id?: number
} = {}): Promise<ResultDataset[]> {
  const { data } = await apiClient.get('/plotting/datasets', { params })
  return data
}

export async function getResultDataset(id: number): Promise<ResultDataset> {
  const { data } = await apiClient.get(`/plotting/datasets/${id}`)
  return data
}

export async function deleteResultDataset(id: number): Promise<{
  dataset_id: number
  plot_projects: number
  artifact_records: number
  removed_files: number
}> {
  const { data } = await apiClient.delete(`/plotting/datasets/${id}`)
  return data
}

export async function createPlotProject(
  datasetId: number,
  name = '',
  recipe?: PlotRecipe,
): Promise<PlotProject> {
  const { data } = await apiClient.post('/plotting/projects', {
    dataset_id: datasetId,
    name,
    recipe,
  })
  return data
}

export async function listPlotProjects(params: {
  project_id?: number
  dataset_id?: number
} = {}): Promise<PlotProject[]> {
  const { data } = await apiClient.get('/plotting/projects', { params })
  return data
}

export async function updatePlotProject(
  id: number,
  recipe: PlotRecipe,
  name?: string,
): Promise<PlotProject> {
  const { data } = await apiClient.patch(`/plotting/projects/${id}`, {
    recipe,
    ...(name === undefined ? {} : { name }),
  })
  return data
}

export async function renderPlotProject(
  id: number,
  format: string,
  dpi = 300,
): Promise<{ project: PlotProject; artifacts: FigureArtifact[] }> {
  const { data } = await apiClient.post(`/plotting/projects/${id}/render`, {
    format,
    dpi,
  })
  return data
}

export async function listLatestPlotArtifacts(
  plotProjectId: number,
): Promise<FigureArtifact[]> {
  const { data } = await apiClient.get(
    `/plotting/projects/${plotProjectId}/artifacts`,
  )
  return data
}

export async function downloadPlotArtifact(artifactId: number): Promise<Blob> {
  const response = await apiClient.get(
    `/plotting/artifacts/${artifactId}/content`,
    { responseType: 'blob', timeout: 0 },
  )
  return response.data
}
