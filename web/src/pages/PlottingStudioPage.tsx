import { useCallback, useEffect, useMemo, useRef, useState, type ComponentType } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import {
  Alert, Button, Card, Checkbox, Col, Descriptions, Empty, Input, Row,
  Select, Space, Spin, Tag, Typography, message,
} from 'antd'
import {
  ArrowLeftOutlined, DownloadOutlined, ExperimentOutlined, ReloadOutlined,
} from '@ant-design/icons'
import {
  createPlotProject,
  createResultDataset,
  downloadPlotArtifact,
  getResultDataset,
  listLatestPlotArtifacts,
  listPlotProjects,
  listResultDatasets,
  renderPlotProject,
  updatePlotProject,
  type FigureArtifact,
  type PlotProject,
  type PlotRecipe,
  type ResultDataset,
} from '../api/plotting'
import { getExperiment } from '../api/experiments'

const statisticLabels: Record<string, string> = {
  auto: '自动推荐',
  none: '不进行组间统计',
  unpaired_ttest: 'Welch 独立样本 t 检验',
  one_way_anova: '单因素 ANOVA',
  mann_whitney: 'Mann–Whitney U',
  kruskal_wallis: 'Kruskal–Wallis',
}

const chartLabels: Record<string, string> = {
  bar: '柱状图 + 个体点',
  box: '箱线图',
  line: '折线图',
}

const GridCol = Col as ComponentType<any>

export default function PlottingStudioPage() {
  const navigate = useNavigate()
  const { experimentId, datasetId } = useParams<{
    experimentId?: string
    datasetId?: string
  }>()
  const [dataset, setDataset] = useState<ResultDataset | null>(null)
  const [plotProject, setPlotProject] = useState<PlotProject | null>(null)
  const [recipe, setRecipe] = useState<PlotRecipe | null>(null)
  const [artifacts, setArtifacts] = useState<FigureArtifact[]>([])
  const [exportFormat, setExportFormat] = useState('svg')
  const [loading, setLoading] = useState(true)
  const [rendering, setRendering] = useState(false)
  const [autoUpdate, setAutoUpdate] = useState(true)
  const [dirty, setDirty] = useState(false)
  const renderSequence = useRef(0)
  const numericExperimentId = Number(experimentId || 0)
  const numericDatasetId = Number(datasetId || 0)

  const loadDataset = useCallback(async (id: number) => {
    const detail = await getResultDataset(id)
    setDataset(detail)
    const projects = await listPlotProjects({ dataset_id: id })
    if (projects.length > 0) {
      let currentProject = projects[0]
      setPlotProject(currentProject)
      const persistedRecipe = currentProject.recipe as Partial<PlotRecipe>
      setRecipe({
        figure_mode: 'single', panel_metrics: [], language: 'en', auto_labels: true,
        ...persistedRecipe,
      } as PlotRecipe)
      let currentArtifacts = await listLatestPlotArtifacts(currentProject.id)
      const currentFigure = currentArtifacts.find(item => item.artifact_type === 'figure')
      const datasetHash = detail.provenance?.content_hash
      const renderedHash = currentFigure?.metadata?.dataset_provenance?.content_hash
      if (detail.provenance?.dynamic && datasetHash && datasetHash !== renderedHash) {
        const rendered = await renderPlotProject(
          currentProject.id,
          currentFigure?.format || 'svg',
        )
        currentProject = rendered.project
        currentArtifacts = rendered.artifacts
        setPlotProject(currentProject)
        message.info('小鼠结果已更新，绘图已自动使用最新数据重新生成')
      }
      setArtifacts(currentArtifacts)
    } else {
      setPlotProject(null)
      setRecipe(null)
      setArtifacts([])
    }
  }, [])

  useEffect(() => {
    if (!numericDatasetId) return
    const refreshWhenVisible = () => {
      if (document.visibilityState === 'visible') {
        void loadDataset(numericDatasetId).catch(() => undefined)
      }
    }
    window.addEventListener('focus', refreshWhenVisible)
    document.addEventListener('visibilitychange', refreshWhenVisible)
    return () => {
      window.removeEventListener('focus', refreshWhenVisible)
      document.removeEventListener('visibilitychange', refreshWhenVisible)
    }
  }, [loadDataset, numericDatasetId])

  useEffect(() => {
    setLoading(true)
    const task = numericDatasetId
      ? loadDataset(numericDatasetId)
      : numericExperimentId
        ? listResultDatasets({ experiment_id: numericExperimentId }).then(items => {
            if (items.length > 0) return loadDataset(items[0].id)
          })
        : Promise.resolve()
    task
      .catch(() => message.error('加载绘图工作区失败'))
      .finally(() => setLoading(false))
  }, [loadDataset, numericDatasetId, numericExperimentId])

  const startRecommended = async () => {
    if (!numericExperimentId && !dataset) return
    setRendering(true)
    try {
      let currentDataset = dataset
      if (!currentDataset) {
        const experiment = await getExperiment(numericExperimentId)
        currentDataset = await createResultDataset(
          [numericExperimentId],
          `${experiment.name} 绘图数据`,
        )
        currentDataset = await getResultDataset(currentDataset.id)
        setDataset(currentDataset)
      }
      let currentProject = plotProject
      if (!currentProject) {
        currentProject = await createPlotProject(currentDataset.id)
        setPlotProject(currentProject)
        setRecipe(currentProject.recipe)
      }
      const rendered = await renderPlotProject(currentProject.id, exportFormat)
      setDataset(await getResultDataset(currentDataset.id))
      setPlotProject(rendered.project)
      setRecipe(rendered.project.recipe)
      setArtifacts(rendered.artifacts)
      message.success('推荐图、数据、统计报告和绘图配方已生成')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '生成推荐图失败')
    } finally {
      setRendering(false)
    }
  }

  const renderRecipe = useCallback(async (nextRecipe: PlotRecipe, notify = false) => {
    if (!plotProject) return
    const sequence = ++renderSequence.current
    setRendering(true)
    try {
      const updated = await updatePlotProject(plotProject.id, nextRecipe)
      const rendered = await renderPlotProject(updated.id, exportFormat)
      if (sequence !== renderSequence.current) return
      if (dataset) setDataset(await getResultDataset(dataset.id))
      setPlotProject(rendered.project)
      setArtifacts(rendered.artifacts)
      if (notify) message.success('图形与配套产物已更新')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '渲染失败')
    } finally {
      if (sequence === renderSequence.current) setRendering(false)
    }
  }, [dataset, exportFormat, plotProject])

  const rerender = async () => {
    if (!recipe) return
    setDirty(false)
    await renderRecipe(recipe, true)
  }

  useEffect(() => {
    if (!autoUpdate || !dirty || !recipe || !plotProject) return
    const timer = window.setTimeout(() => {
      setDirty(false)
      void renderRecipe(recipe)
    }, 650)
    return () => window.clearTimeout(timer)
  }, [autoUpdate, dirty, plotProject, recipe, renderRecipe])

  const setField = <K extends keyof PlotRecipe>(key: K, value: PlotRecipe[K]) => {
    setRecipe(current => current ? { ...current, [key]: value } : current)
    setDirty(true)
  }

  const figure = artifacts.find(item => item.artifact_type === 'figure')
  const publicationChecks = figure?.metadata?.publication_checks
  const downloads = artifacts.filter(item => item.artifact_type !== 'figure')
  const capabilities = dataset?.capabilities
  const metric = useMemo(
    () => capabilities?.metrics.find(item => item.key === recipe?.metric_key),
    [capabilities, recipe?.metric_key],
  )

  const saveArtifact = async (item: FigureArtifact) => {
    try {
      const blob = await downloadPlotArtifact(item.id)
      const objectUrl = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      const baseName = item.artifact_type === 'figure'
        ? `mousetrack-${dataset?.paradigm || 'figure'}`
        : `mousetrack-${dataset?.paradigm || 'results'}-${item.artifact_type}`
      anchor.href = objectUrl
      anchor.download = `${baseName}.${item.format}`
      anchor.style.display = 'none'
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
      message.success(`已请求下载 ${anchor.download}`)
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '下载文件失败')
    }
  }

  if (loading) {
    return <div className="plot-loading"><Spin size="large" /></div>
  }

  if (!dataset || !plotProject || !recipe) {
    return (
      <div className="plotting-workspace">
        <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/plotting')} style={{ marginBottom: 12 }}>
          返回数据集列表
        </Button>
        <Typography.Title level={4}>科研绘图工作区</Typography.Title>
        <Card>
          <Empty
            description={
              dataset
                ? '该数据集还没有绘图项目'
                : '当前实验还没有结果数据集'
            }
          >
            <Button
              type="primary"
              icon={<ExperimentOutlined />}
              loading={rendering}
              onClick={startRecommended}
            >
              生成推荐图
            </Button>
          </Empty>
        </Card>
      </div>
    )
  }

  return (
    <div className="plotting-workspace">
      <div className="plot-heading">
        <div>
          <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/plotting')} style={{ marginBottom: 8 }}>
            返回数据集列表
          </Button>
          <Typography.Title level={4}>科研绘图工作区</Typography.Title>
          <Space>
            <Tag color="cyan">{dataset.paradigm}</Tag>
            {dataset.provenance?.dynamic && (
              <Tag color="green">随小鼠管理结果动态更新</Tag>
            )}
            <Typography.Text>{dataset.name}</Typography.Text>
            <Typography.Text type="secondary">{dataset.row_count} 行数据</Typography.Text>
            {dataset.provenance?.last_synced_at && (
              <Typography.Text type="secondary">
                同步于 {new Date(dataset.provenance.last_synced_at).toLocaleString()}
              </Typography.Text>
            )}
          </Space>
        </div>
        <Space>
          <Select
            value={exportFormat}
            style={{ width: 100 }}
            onChange={value => {
              setExportFormat(value)
              setDirty(true)
            }}
            options={(capabilities?.export_formats || ['png']).map(value => ({
              label: value.toUpperCase(),
              value,
            }))}
          />
          <Button
            type={autoUpdate ? 'default' : 'primary'}
            icon={<ReloadOutlined />}
            loading={rendering}
            onClick={rerender}
          >
            立即更新
          </Button>
        </Space>
      </div>

      <Row gutter={16}>
        <GridCol xs={24} xl={8}>
          <Card title="数据与统计设计" className="plot-config-card">
            <label>绘图预设</label>
            <Select
              aria-label="绘图预设"
              value={recipe.figure_mode || 'single'}
              onChange={value => {
                if (value === 'core_panel') {
                  setRecipe(current => current ? {
                    ...current,
                    figure_mode: 'core_panel',
                    panel_metrics: capabilities?.core_figure_metrics || [],
                    language: 'en',
                    auto_labels: true,
                    chart_type: 'box',
                    title: `${dataset.paradigm} behavioral outcomes`,
                  } : current)
                } else {
                  setRecipe(current => current ? {
                    ...current,
                    figure_mode: 'single',
                    panel_metrics: [],
                  } : current)
                }
                setDirty(true)
              }}
              options={[
                { value: 'core_panel', label: `${dataset.paradigm} 正文核心指标组图` },
                { value: 'single', label: '单指标图' },
              ]}
            />

            <label>指标</label>
            <Select
              aria-label="绘图指标"
              value={recipe.metric_key}
              disabled={recipe.figure_mode === 'core_panel'}
              onChange={value => {
                const selected = capabilities?.metrics.find(item => item.key === value)
                setRecipe(current => current ? {
                  ...current,
                  metric_key: value,
                  title: selected?.publication_label || selected?.label || value,
                  y_label: selected
                    ? `${selected.publication_label || selected.label}${(selected.publication_unit ?? selected.unit) ? ` (${selected.publication_unit ?? selected.unit})` : ''}`
                    : value,
                } : current)
                setDirty(true)
              }}
              options={(capabilities?.metrics || []).map(item => ({
                value: item.key,
                label: `${item.label}${item.unit ? ` · ${item.unit}` : ''}`,
              }))}
            />

            <label>分组字段</label>
            <Select
              aria-label="绘图分组字段"
              value={recipe.group_by}
              onChange={value => setField('group_by', value)}
              options={[
                { value: '', label: '不分组' },
                ...(capabilities?.group_fields || []).map(value => ({
                  value,
                  label: value,
                })),
              ]}
            />

            <label>图形</label>
            <Select
              aria-label="绘图类型"
              value={recipe.chart_type}
              onChange={value => setField('chart_type', value)}
              options={(capabilities?.chart_types || []).map(value => ({
                value,
                label: chartLabels[value] || value,
              }))}
            />

            <label>统计方法</label>
            <Select
              aria-label="统计方法"
              value={recipe.statistics_method}
              onChange={value => setField('statistics_method', value)}
              options={(capabilities?.statistics_methods || []).map(value => ({
                value,
                label: statisticLabels[value] || value,
              }))}
            />

            <label>重复实验处理</label>
            <Alert
              type={dataset?.provenance?.selection_owner === 'mouse_experiment_database' ? 'success' : 'warning'}
              showIcon
              message={dataset?.provenance?.selection_owner === 'mouse_experiment_database'
                ? '已按小鼠实验数据库中确认的规则整理'
                : '这是旧版数据集；建议从科研绘图首页按实验类型和小鼠重新创建'}
            />
            {recipe.repeat_handling === 'all_sessions' && (
              <Alert
                type="warning"
                showIcon
                message="全部场次不等于独立生物学重复；组间推断统计请谨慎使用。"
              />
            )}

            <label>期刊主题</label>
            <Select
              aria-label="期刊主题"
              value={recipe.theme}
              onChange={value => setField('theme', value)}
              options={(capabilities?.themes || []).map(value => ({
                value,
                label: value,
              }))}
            />

            <label>图标题</label>
            <Input
              value={recipe.title}
              disabled={recipe.auto_labels && recipe.figure_mode === 'single'}
              onChange={event => setField('title', event.target.value)}
            />
            <Checkbox
              checked={recipe.auto_labels ?? true}
              onChange={event => setField('auto_labels', event.target.checked)}
            >
              自动使用英文标题与坐标标签
            </Checkbox>
            <Checkbox
              checked={autoUpdate}
              onChange={event => setAutoUpdate(event.target.checked)}
            >
              参数改变后自动更新（650 ms 防抖）
            </Checkbox>
            <Checkbox
              checked={recipe.show_points}
              onChange={event => setField('show_points', event.target.checked)}
            >
              显示每只小鼠的个体点
            </Checkbox>
            {recipe.chart_type === 'box' && (
              <Checkbox
                checked={recipe.show_violin}
                onChange={event => setField('show_violin', event.target.checked)}
              >
                显示小提琴分布
              </Checkbox>
            )}
          </Card>
        </GridCol>

        <GridCol xs={24} xl={16}>
          <Card
            title={metric?.label || recipe.metric_key}
            extra={(
              <Space>
                {rendering && <Tag color="processing">正在自动更新</Tag>}
                {!rendering && plotProject.status === 'rendered' && <Tag color="green">已渲染</Tag>}
              </Space>
            )}
          >
            {figure ? (
              <div className="figure-preview">
                <img src={figure.content_url} alt={recipe.title || '行为学统计图'} />
              </div>
            ) : (
              <Empty description="修改设置后点击“更新图与导出”" />
            )}
          </Card>

          {publicationChecks && (
            <Alert
              style={{ marginTop: 16 }}
              showIcon
              type={publicationChecks.passed ? 'success' : 'warning'}
              message={publicationChecks.passed ? '发表图基础检查通过' : '发表图仍有待改进项'}
              description={publicationChecks.warnings?.length
                ? publicationChecks.warnings.join(' ')
                : '英文标签、分辨率和个体点视觉编码均符合当前发表预设。'}
            />
          )}

          <Card title="统计结果" style={{ marginTop: 16 }}>
            {plotProject.statistics?.summary ? (
              <>
                <Descriptions size="small" column={3}>
                  <Descriptions.Item label="方法">
                    {plotProject.statistics.method}
                  </Descriptions.Item>
                  <Descriptions.Item label="P 值">
                    {plotProject.statistics.p_value ?? '—'}
                  </Descriptions.Item>
                  <Descriptions.Item label="显著性">
                    {plotProject.statistics.significance ?? '—'}
                  </Descriptions.Item>
                </Descriptions>
                <pre className="statistics-summary">
                  {plotProject.statistics.summary}
                </pre>
              </>
            ) : (
              <Alert type="info" showIcon message="渲染后生成统计结果" />
            )}
          </Card>

          {artifacts.length > 0 && (
            <Card title="本次导出产物" style={{ marginTop: 16 }}>
              <Space wrap>
                {figure && (
                  <Button
                    icon={<DownloadOutlined />}
                    href={figure.content_url}
                    download
                    onClick={event => {
                      event.preventDefault()
                      void saveArtifact(figure)
                    }}
                  >
                    下载 {figure.format.toUpperCase()}
                  </Button>
                )}
                {downloads.map(item => (
                  <Button
                    key={item.id}
                    href={item.content_url}
                    download
                    onClick={event => {
                      event.preventDefault()
                      void saveArtifact(item)
                    }}
                  >
                    {item.artifact_type === 'data'
                      ? '数据 CSV'
                      : item.artifact_type === 'recipe'
                        ? '绘图配方'
                        : '统计报告'}
                  </Button>
                ))}
              </Space>
            </Card>
          )}
        </GridCol>
      </Row>
    </div>
  )
}
