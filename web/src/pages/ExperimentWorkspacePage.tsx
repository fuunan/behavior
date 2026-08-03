import { useEffect, useMemo, useRef, useState, type ComponentType } from 'react'
import dayjs from 'dayjs'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import {
  Alert, Button, Card, Col, Descriptions, Empty, Input, InputNumber, message,
  Progress, Radio, Row, Select, Space, Statistic, Steps, Switch, Table, Tag, Typography,
  Upload,
} from 'antd'
import type { RadioChangeEvent } from 'antd'
import {
  ArrowLeftOutlined, FolderOpenOutlined, PlayCircleOutlined, SaveOutlined,
  StopOutlined, UploadOutlined,
} from '@ant-design/icons'
import BarnesWorkflowPage from './BarnesWorkflowPage'
import CalibrationEditor from '../components/CalibrationEditor'
import TrajectoryReviewPlayer from '../components/TrajectoryReviewPlayer'
import {
  getExperiment, listExperimentMice, listProjectExperimentRecords, type Experiment,
} from '../api/experiments'
import type { Mouse } from '../api/mice'
import {
  analyzeWorkflow, confirmWorkflowImport, getWorkflow, getWorkflowResults,
  listParadigms, previewWorkflowImport, recalculateThreeChamberResult,
  saveWorkflowCalibration,
  type ParadigmDefinition, type WorkflowImportRow,
} from '../api/workflows'
import {
  cancelAnalysisBatch, createAnalysisBatch, getActiveAnalysisJob,
  startAnalysisBatch, type AnalysisJob,
} from '../api/analysisBatches'
import { useAnalysisJobPolling } from '../useAnalysisJobPolling'

const { Title, Text, Paragraph } = Typography
const GridCol = Col as ComponentType<any>
const workflowLabels = ['导入与整理', '装置标定', '分析方案', '轨迹预览', '结果']
const ANALYSIS_STAGE_LABELS: Record<string, string> = {
  queued: '等待后台调度',
  preparing: '准备实验记录',
  resolving_inputs: '解析已分配视频',
  tracking: '逐帧追踪',
  analyzing: '计算行为指标',
  persisting: '保存结果',
  completed: '分析完成',
  canceled: '已终止',
  failed: '分析失败',
}
const METRIC_META: Record<string, { label: string; unit?: string }> = {
  total_dist: { label: '总移动距离', unit: 'cm' },
  velocity: { label: '平均速度', unit: 'cm/s' },
  immobility_time: { label: '静止时间', unit: 's' },
  center_time: { label: '中心区停留', unit: 's' },
  periphery_time: { label: '周边区停留', unit: 's' },
  center_entries: { label: '中心区进入', unit: '次' },
  open_time: { label: '开放臂停留', unit: 's' },
  close_time: { label: '闭合臂停留', unit: 's' },
  open_entries: { label: '开放臂进入', unit: '次' },
  close_entries: { label: '闭合臂进入', unit: '次' },
  open_pct: { label: '开放臂时间占比', unit: '%' },
  T_familiar: { label: '熟悉物体探索', unit: 's' },
  T_novel: { label: '新物体探索', unit: 's' },
  DI: { label: '辨别指数' },
  PI: { label: '偏好指数' },
  total_exploration_time: { label: '总探索时间', unit: 's' },
  P2_SI: { label: '社交偏好指数' },
  P3_NPI: { label: '社交新奇偏好指数' },
  P1_cage_climb_candidate_time: { label: '适应期疑似爬笼时间', unit: 's' },
  P2_cage_climb_candidate_time: { label: '社交期疑似爬笼时间', unit: 's' },
  P3_cage_climb_candidate_time: { label: '新奇期疑似爬笼时间', unit: 's' },
  P2_social_cage_time: { label: '社交侧笼体核心停留', unit: 's' },
  P2_empty_cage_time: { label: '空侧笼体核心停留', unit: 's' },
  P3_novel_cage_time: { label: '新奇侧笼体核心停留', unit: 's' },
  P3_familiar_cage_time: { label: '熟悉侧笼体核心停留', unit: 's' },
  P2_social_zone_time: { label: '社交区停留', unit: 's' },
  P3_novel_zone_time: { label: '新奇社交区停留', unit: 's' },
}

function metricDisplay(key: string, value: unknown) {
  const numeric = Number(value)
  if (Number.isFinite(numeric)) {
    return Math.abs(numeric) >= 100 ? numeric.toFixed(1) : numeric.toFixed(2)
  }
  return String(value ?? '—')
}

function parseTrackingCsv(text: string) {
  const lines = text.replace(/^\uFEFF/, '').split(/\r?\n/).filter(line => line.trim())
  if (lines.length < 2) throw new Error('CSV 中没有可用的追踪数据')
  const headers = lines[0].split(',').map(item => item.trim())
  if (!headers.includes('X') || !headers.includes('Y')) {
    throw new Error('追踪 CSV 必须包含 X 和 Y 列')
  }
  return lines.slice(1).map(line => {
    const cells = line.split(',')
    return Object.fromEntries(headers.map((header, index) => {
      const value = cells[index]?.trim() ?? ''
      const numeric = Number(value)
      return [header, value !== '' && Number.isFinite(numeric) ? numeric : value]
    }))
  })
}

export default function ExperimentWorkspacePage({
  refreshKey,
}: {
  refreshKey?: string
}) {
  const { experimentId } = useParams<{ experimentId: string }>()
  const [searchParams] = useSearchParams()
  const recordId = Number(searchParams.get('record_id') || 0)
  const returnTo = searchParams.get('return_to')
  const id = Number(experimentId)
  const navigate = useNavigate()
  const [experiment, setExperiment] = useState<Experiment>()
  const [definition, setDefinition] = useState<ParadigmDefinition>()
  const [selectedMouseId, setSelectedMouseId] = useState<number>()
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setSelectedMouseId(undefined)
    Promise.all([getExperiment(id), listParadigms()])
      .then(async ([nextExperiment, definitions]) => {
        setExperiment(nextExperiment)
        setDefinition(definitions.find(item => item.code === nextExperiment.paradigm))
        if (recordId) {
          const records = await listProjectExperimentRecords(nextExperiment.project_id)
          const selected = records.find(item => item.id === recordId)
          if (selected && selected.experiment_id === id) {
            setSelectedMouseId(selected.mouse_db_id)
          }
        }
      })
      .catch(() => message.error('无法加载实验工作台'))
      .finally(() => setLoading(false))
  }, [id, recordId])

  if (loading) return <Card loading />
  if (experiment?.paradigm === 'BARNES') return <BarnesWorkflowPage />
  if (!experiment || !definition) {
    return <Empty description="实验范式未注册" />
  }
  return (
    <GenericWorkspace
      experiment={experiment}
      definition={definition}
      onBack={() => navigate(
        returnTo === 'batch'
          ? '/batch'
          : `/colony?project_id=${experiment.project_id}`,
      )}
      onPlot={() => navigate('/plotting')}
      onOpenPreprocessing={() => navigate('/preprocessing')}
      refreshKey={refreshKey}
      selectedMouseId={selectedMouseId}
      experimentRecordId={recordId}
    />
  )
}

function GenericWorkspace({
  experiment,
  definition,
  onBack,
  onPlot,
  onOpenPreprocessing,
  refreshKey,
  selectedMouseId,
  experimentRecordId,
}: {
  experiment: Experiment
  definition: ParadigmDefinition
  onBack: () => void
  onPlot: () => void
  onOpenPreprocessing: () => void
  refreshKey?: string
  selectedMouseId?: number
  experimentRecordId: number
}) {
  const [step, setStep] = useState(0)
  const [maxReachableStep, setMaxReachableStep] = useState(0)
  const [busy, setBusy] = useState(false)
  const [analysisJob, setAnalysisJob] = useState<AnalysisJob>()
  const handledJobIds = useRef(new Set<number>())
  const [folderPath, setFolderPath] = useState('')
  const [rows, setRows] = useState<WorkflowImportRow[]>([])
  const [experimentMice, setExperimentMice] = useState<Mouse[]>([])
  const [summary, setSummary] = useState<Record<string, number>>({})
  const [subject, setSubject] = useState('')
  const [calibrationConfig, setCalibrationConfig] = useState<Record<string, any>>(
    structuredClone(definition.default_calibration),
  )
  const [calibrationStage, setCalibrationStage] = useState(0)
  const [saveCalibrationAsDefault, setSaveCalibrationAsDefault] = useState(false)
  const primaryMouse = experimentMice.find(item => item.id === selectedMouseId)
    || experimentMice[0]
  const [trackingMode, setTrackingMode] = useState<'assigned_video' | 'uploaded_csv'>(
    'assigned_video',
  )
  const [trackingData, setTrackingData] = useState<Array<Record<string, unknown>>>()
  const [phaseTrackingData, setPhaseTrackingData] = useState<
    Record<string, Array<Record<string, unknown>>>
  >({})
  const [trackingFiles, setTrackingFiles] = useState<Record<string, string>>({})
  const [trackingParams, setTrackingParams] = useState({
    background_samples: Number(definition.tracking_defaults?.background_samples || 100),
    difference_threshold: Number(definition.tracking_defaults?.difference_threshold || 50),
    min_area_px: Number(definition.tracking_defaults?.min_area_px || 20),
    max_area_px: Number(definition.tracking_defaults?.max_area_px || 2000),
    max_link_distance_px: Number(
      definition.tracking_defaults?.max_link_distance_px || 45,
    ),
    max_gap_frames: Number(definition.tracking_defaults?.max_gap_frames || 15),
    component_merge_distance_px: Number(
      definition.tracking_defaults?.component_merge_distance_px ?? 15,
    ),
    erosion_iterations: Number(
      definition.tracking_defaults?.erosion_iterations ?? 2,
    ),
    background_method: definition.tracking_defaults?.background_method || 'mean',
  })
  const [forceTrackingRerun, setForceTrackingRerun] = useState(false)
  const [analysis, setAnalysis] = useState<any>()
  const [results, setResults] = useState<any>({ analyses: [], review_events: [] })
  const [selectedAnalysisId, setSelectedAnalysisId] = useState<string>()
  const [resultSocialSide, setResultSocialSide] = useState<'left' | 'right'>(
    (calibrationConfig.social_side === 'right' ? 'right' : 'left'),
  )
  const [recalculatingSide, setRecalculatingSide] = useState(false)

  const subjects = useMemo(
    () => Array.from(new Set(rows.map(row => row.subject_label).filter(Boolean))),
    [rows],
  )
  const phaseOptions = useMemo(
    () => definition.input_contract.slots.map(slot => ({
      value: slot.key,
      label: slot.label,
    })),
    [definition.input_contract.slots],
  )
  const phaseLabel = (phase: string) => (
    definition.input_contract.slots.find(slot => slot.key === phase)?.label || phase
  )

  useEffect(() => {
    Promise.all([
      listExperimentMice(experiment.id),
      getWorkflow(experiment.id),
      getWorkflowResults(experiment.id),
    ]).then(
      ([mice, workflow, workflowResults]) => {
      setExperimentMice(mice)
      setResults(workflowResults)
      setSelectedAnalysisId(undefined)
      if (workflow.videos?.length) {
        setRows(workflow.videos)
        const labels = Array.from(new Set(
          workflow.videos.map((row: WorkflowImportRow) => row.subject_label),
        )) as string[]
        setSubject(mice[0]?.mouse_id || labels[0] || '')
      } else {
        setSubject(mice[0]?.mouse_id || '')
      }
      if (workflow.calibrations?.experiment?.config) {
        setCalibrationConfig(workflow.calibrations.experiment.config)
      } else if (workflow.calibration_template) {
        setCalibrationConfig(workflow.calibration_template)
      }

      // A worker can finish writing the analysis before the experiment
      // manifest state is committed. When the page is reopened in that
      // interval, the result list is the durable source of truth and should
      // take the researcher to review instead of back to the analysis form.
      const visibleMouseId = selectedMouseId || mice[0]?.id
      const hasAvailableResult = (workflowResults.analyses || []).some(
        (item: any) => Number(item.mouse_id) === Number(visibleMouseId)
          && ['available', 'accepted'].includes(item.review_status),
      )
      if (workflow.state === 'completed') {
        setStep(4)
        setMaxReachableStep(4)
      } else if (workflow.state === 'review_pending' || hasAvailableResult) {
        setStep(3)
        setMaxReachableStep(current => Math.max(current, 4))
      } else if (workflow.state === 'calibrated') {
        setStep(2)
        setMaxReachableStep(2)
      } else if (workflow.state === 'imported') {
        setStep(1)
        setMaxReachableStep(1)
      }
    }).catch(() => {
      setExperimentMice([])
    })
  }, [experiment.id, refreshKey])

  useEffect(() => {
    if (!experimentRecordId) return
    getActiveAnalysisJob(experimentRecordId)
      .then(job => {
        if (job) setAnalysisJob(job)
      })
      .catch(() => undefined)
  }, [experimentRecordId, refreshKey])

  useAnalysisJobPolling({ job: analysisJob, onUpdate: setAnalysisJob })

  useEffect(() => {
    if (
      !analysisJob
      || !['completed', 'failed', 'canceled'].includes(analysisJob.status)
      || handledJobIds.current.has(analysisJob.id)
    ) return
    let disposed = false
    if (analysisJob.status === 'completed') {
      getWorkflowResults(experiment.id).then(nextResults => {
        if (disposed) return
        handledJobIds.current.add(analysisJob.id)
        setResults(nextResults)
        setAnalysis(nextResults.analyses?.find(
          (item: any) => String(item.id) === String(analysisJob.analysis_id),
        ))
        setSelectedAnalysisId(String(analysisJob.analysis_id || ''))
        setStep(3)
        setMaxReachableStep(current => Math.max(current, 4))
        message.success('后台分析完成')
      }).catch(() => {
        if (!disposed) message.error('分析已完成，但结果刷新失败；请重新进入工作台')
      })
    } else {
      handledJobIds.current.add(analysisJob.id)
      if (analysisJob.status === 'canceled') {
        message.info('分析已终止，已完成的正式结果不受影响')
      } else {
        message.error(analysisJob.error_message || '后台分析失败')
      }
    }
    return () => {
      disposed = true
    }
  }, [
    analysisJob?.id,
    analysisJob?.status,
    analysisJob?.analysis_id,
    analysisJob?.error_message,
    experiment.id,
  ])

  const preview = async () => {
    if (!folderPath.trim()) return
    setBusy(true)
    try {
      const data = await previewWorkflowImport(experiment.id, [folderPath.trim()])
      const onlyMouse = experimentMice.length === 1 ? experimentMice[0] : undefined
      const nextRows = onlyMouse
        ? data.rows.map(row => ({
            ...row,
            mouse_id: onlyMouse.id,
            subject_label: onlyMouse.mouse_id,
          }))
        : data.rows
      setRows(nextRows)
      setSummary(data.summary)
      setSubject(nextRows[0]?.subject_label || '')
      if (!data.rows.length) message.warning('该路径下没有识别到视频')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '读取视频失败')
    } finally {
      setBusy(false)
    }
  }

  const confirmImport = async () => {
    setBusy(true)
    try {
      await confirmWorkflowImport(experiment.id, rows)
      setStep(1)
      setMaxReachableStep(current => Math.max(current, 1))
      message.success('视频清单已写入本机项目')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '确认导入失败')
    } finally {
      setBusy(false)
    }
  }

  const saveCalibration = async () => {
    const scaleLine = calibrationConfig.scale_line
    if (
      !scaleLine
      || Math.hypot(scaleLine.x2 - scaleLine.x1, scaleLine.y2 - scaleLine.y1) < 2
      || !Number(scaleLine.real_length_cm)
    ) {
      message.warning('请先在背景图上绘制标尺并输入真实长度')
      setCalibrationStage(1)
      return
    }
    try {
      setBusy(true)
      await saveWorkflowCalibration(
        experiment.id,
        'experiment',
        calibrationConfig,
        saveCalibrationAsDefault,
      )
      setStep(2)
      setMaxReachableStep(current => Math.max(current, 2))
      message.success(
        saveCalibrationAsDefault
          ? '装置标定已保存，并设为该项目此范式的默认模板'
          : '装置标定已保存',
      )
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '保存标定失败')
    } finally {
      setBusy(false)
    }
  }

  const analyze = async () => {
    const experimentMouse = primaryMouse
    const analysisSubject = experimentMouse?.mouse_id || subject
    if (!analysisSubject || !experimentMouse) {
      message.warning('当前实验记录没有关联小鼠，无法保存分析结果')
      return
    }
    const phased = definition.tracking_shape === 'phased'
    if (
      trackingMode === 'uploaded_csv'
      && (
        (!phased && !trackingData?.length)
        || (phased && definition.phases.some(phase => !phaseTrackingData[phase]?.length))
      )
    ) {
      message.warning('请为全部必需阶段选择追踪 CSV 文件')
      return
    }
    setBusy(true)
    try {
      if (trackingMode === 'assigned_video') {
        if (!experimentRecordId) {
          message.warning('当前入口缺少小鼠实验记录标识，请从小鼠实验数据库重新进入')
          return
        }
        const batch = await createAnalysisBatch({
          project_id: experiment.project_id,
          record_ids: [experimentRecordId],
          name: `${analysisSubject} · ${definition.name}分析`,
          requested_backend: 'auto',
          resource_profile: 'balanced',
          settings_snapshot: {
            source: 'experiment-workspace',
            tracking_params: trackingParams,
            execution_options: {
              force_tracking_rerun: forceTrackingRerun,
            },
          },
        })
        const started = await startAnalysisBatch(batch.id)
        setAnalysisJob(started.jobs[0])
        message.success('分析已转入后台；切换小鼠或页面不会终止任务')
        return
      }
      const data = await analyzeWorkflow(
        experiment.id,
        analysisSubject,
        experimentMouse.id,
        {
          trackingMode: 'uploaded_csv',
          trackingData: phased ? phaseTrackingData : trackingData,
        },
      )
      setAnalysis(data)
      setStep(3)
      setMaxReachableStep(current => Math.max(current, 4))
      try {
        const nextResults = await getWorkflowResults(experiment.id)
        setResults(nextResults)
        setSelectedAnalysisId(String(data.id))
      } catch {
        // The review stage can refresh its manifest independently.
      }
      message.success('分析完成')
    } catch (error: any) {
      const detail = error?.response?.data?.detail
      message.error(
        typeof detail === 'string'
          ? detail
          : detail?.message || '追踪或分析失败，请检查视频与参数',
      )
    } finally {
      setBusy(false)
    }
  }

  const cancelAnalysis = async () => {
    if (!analysisJob) return
    try {
      const batch = await cancelAnalysisBatch(analysisJob.batch_id)
      const nextJob = batch.jobs.find(item => item.id === analysisJob.id)
      if (nextJob) setAnalysisJob(nextJob)
      message.info('已请求终止；追踪会在最近的安全检查点停止')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '无法终止分析任务')
    }
  }

  const importColumns = [
    { title: '文件', dataIndex: 'file_name', ellipsis: true },
    {
      title: '受试者',
      dataIndex: 'subject_label',
      render: (value: string, row: WorkflowImportRow) => (
        <Input
          value={value}
          onChange={event => setRows(current => current.map(item => (
            item.id === row.id ? { ...item, subject_label: event.target.value } : item
          )))}
        />
      ),
    },
    {
      title: '鼠库绑定',
      dataIndex: 'mouse_id',
      render: (value: number | null, row: WorkflowImportRow) => (
        <Select
          allowClear
          value={value || undefined}
          placeholder="选择实验小鼠"
          style={{ width: 180 }}
          options={experimentMice.map(mouse => ({
            value: mouse.id,
            label: `${mouse.mouse_id} · ${mouse.genotype || '—'}`,
          }))}
          onChange={mouseId => {
            const mouse = experimentMice.find(item => item.id === mouseId)
            if (mouse) {
              setSubject(current => current === row.subject_label ? mouse.mouse_id : current)
            }
            setRows(current => current.map(item => (
              item.id === row.id
                ? { ...item, mouse_id: mouseId || null, subject_label: mouse?.mouse_id || item.subject_label }
                : item
            )))
          }}
        />
      ),
    },
    {
      title: '实验阶段（必选）',
      dataIndex: 'phase',
      render: (value: string, row: WorkflowImportRow) => (
        <Select
          value={value}
          aria-label={`${row.file_name} 实验阶段`}
          style={{ width: 180 }}
          options={phaseOptions}
          onChange={phase => setRows(current => current.map(item => (
            item.id === row.id ? { ...item, phase } : item
          )))}
        />
      ),
    },
    {
      title: '识别',
      dataIndex: 'recognition_status',
      render: (value: string) => (
        <Tag color={value === 'needs_confirmation' ? 'orange' : 'green'}>
          {value === 'needs_confirmation' ? '需确认' : '已识别'}
        </Tag>
      ),
    },
  ]
  const allAnalyses = results.analyses?.length
    ? results.analyses
    : analysis ? [analysis] : []
  const analyses = primaryMouse
    ? allAnalyses.filter((item: any) => (
        Number(item.mouse_id) === primaryMouse.id
        || (!item.mouse_id && item.subject_label === primaryMouse.mouse_id)
      ))
    : allAnalyses
  const latestAnalysis = analyses[analyses.length - 1]
  const latestAvailableAnalysis = [...analyses].reverse().find(
    (item: any) => ['available', 'accepted'].includes(item.review_status),
  )
  const displayedAnalysis = analyses.find(
    (item: any) => String(item.id) === String(selectedAnalysisId),
  ) || latestAvailableAnalysis || latestAnalysis
  const resultAnalysis = displayedAnalysis
  const hasDisplayedTracking = Boolean(
    displayedAnalysis?.tracking_artifacts
    && Object.keys(displayedAnalysis.tracking_artifacts).length,
  )
  const qualityEvents = (results.review_events || []).filter(
    (event: any) => (
      event.analysis_id === displayedAnalysis?.id
      && ['flagged', 'informational'].includes(event.status)
    ),
  )
  const otherReviews = qualityEvents.filter(
    (event: any) => event.type !== 'trajectory_quality',
  )
  const trackingExecutionLabel = (item: any) => (
    item.run_provenance?.tracking_execution === 'full_rerun'
      ? '完整重跑'
      : item.run_provenance?.tracking_execution === 'cache_reuse'
        ? '复用缓存'
        : item.recalculated_from_analysis_id ? '指标重算' : '历史分析'
  )
  const analysisVersionOptions = [...analyses].reverse().map((item: any) => ({
    value: String(item.id),
    label: `v${item.analysis_revision || analyses.indexOf(item) + 1} · ${trackingExecutionLabel(item)} · ${item.is_latest_revision === false ? '历史版本' : '当前版本'} · ${item.created_at ? dayjs(item.created_at).format('MM-DD HH:mm:ss') : '未记录时间'}`,
  }))
  const resultTrajectoryUrl = resultAnalysis
    ? `/api/v1/workflows/experiments/${experiment.id}/analyses/${resultAnalysis.id}/trajectory-preview`
    : ''
  const resultHeatmapUrl = resultAnalysis
    ? `/api/v1/workflows/experiments/${experiment.id}/analyses/${resultAnalysis.id}/heatmap`
    : ''
  const usedSocialSide = (
    resultAnalysis?.indicators?.social_side_used
    || calibrationConfig.social_side
    || 'left'
  ) as 'left' | 'right'

  useEffect(() => {
    if (definition.code !== '3CT') return
    setResultSocialSide(usedSocialSide)
  }, [definition.code, resultAnalysis?.id, usedSocialSide])

  const recalculateSocialSide = async () => {
    if (!resultAnalysis) return
    setRecalculatingSide(true)
    try {
      const next = await recalculateThreeChamberResult(
        experiment.id,
        resultAnalysis.id,
        resultSocialSide,
      )
      const nextResults = await getWorkflowResults(experiment.id)
      setAnalysis(next)
      setResults(nextResults)
      setSelectedAnalysisId(String(next.id))
      setCalibrationConfig(current => ({
        ...current,
        social_side: resultSocialSide,
        social_side_source: 'result_recalculation',
      }))
      setStep(4)
      setMaxReachableStep(current => Math.max(current, 4))
      message.success('已复用现有轨迹重新计算指标，并保存为新的分析版本')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '重新计算三箱指标失败')
    } finally {
      setRecalculatingSide(false)
    }
  }

  return (
    <div className="experiment-workspace">
      <div className="workflow-heading">
        <Space>
          <Button type="text" icon={<ArrowLeftOutlined />} onClick={onBack} />
          <div>
            <Title level={3} style={{ margin: 0 }}>{experiment.name}</Title>
            <Text type="secondary">实验数据处理 · 本机运行 · 数据不上传</Text>
          </div>
        </Space>
        <Space>
          <Tag color="cyan">{definition.code}</Tag>
          <Text type="secondary">{definition.name}</Text>
        </Space>
      </div>

      <Card className="workflow-steps">
        <Steps
          current={step}
          items={workflowLabels.map(label => ({ title: label }))}
          // Steps are navigation, not a one-way wizard.  A user may inspect
          // any stage after leaving it; stage actions themselves still
          // enforce readiness and the result page shows its current status.
          onChange={next => setStep(next)}
        />
      </Card>

      {step === 0 && (
        <Card title="本条实验记录尚未分配视频">
          <Alert
            type="info"
            showIcon
            message="请先完成视频预处理和人工分配"
            description="视频预处理工作台会先生成可辨认的标准视频子单元，再由你选择小鼠、实验记录和输入槽位。完成分配后，从这里继续进行装置标定、追踪和分析。"
            action={(
              <Button type="primary" onClick={onOpenPreprocessing}>
                进入视频预处理
              </Button>
            )}
          />
        </Card>
      )}

      {step === 1 && (
        <Card title={`${definition.name}装置标定`}>
          <Steps
            size="small"
            current={calibrationStage}
            items={[
              { title: '设置分析区域' },
              { title: '绘制比例标尺' },
            ]}
            style={{ maxWidth: 620, marginBottom: 20 }}
          />
          <Alert
            type="info"
            showIcon
            message={calibrationStage === 0
              ? `设置区域：${definition.required_calibration.join('、')}`
              : '设置空间比例尺'}
            description={calibrationStage === 0
              ? '请根据视频背景帧调整实验区域。彩色区域和控制点均可直接拖动。'
              : '在背景图中选择长度已知的装置边缘画一条线，然后输入这条线的真实长度。'}
            style={{ marginBottom: 18 }}
          />
          <Row gutter={24}>
            <GridCol xs={24} lg={15}>
              <CalibrationEditor
                experimentId={experiment.id}
                paradigm={definition.code}
                value={calibrationConfig}
                systemDefault={definition.default_calibration}
                onChange={setCalibrationConfig}
                mode={calibrationStage === 0 ? 'regions' : 'scale'}
              />
            </GridCol>
            <GridCol xs={24} lg={9}>
              <Descriptions column={1} size="small" bordered>
                <Descriptions.Item label="标定范围">整个实验</Descriptions.Item>
                <Descriptions.Item label="阶段">
                  {definition.phases.map(phaseLabel).join(' / ')}
                </Descriptions.Item>
                <Descriptions.Item label="关键点">{definition.keypoints.join(' / ')}</Descriptions.Item>
                <Descriptions.Item label="可调整内容">区域、比例尺和实验侧别</Descriptions.Item>
              </Descriptions>
              {calibrationStage === 1 && (
                <Space style={{ marginTop: 18 }}>
                  <Switch
                    checked={saveCalibrationAsDefault}
                    onChange={setSaveCalibrationAsDefault}
                  />
                  <Text>保存为该项目此范式的默认标定</Text>
                </Space>
              )}
              <Space style={{ display: 'flex', marginTop: 18 }}>
                {calibrationStage === 1 && (
                  <Button onClick={() => setCalibrationStage(0)}>返回区域设置</Button>
                )}
                <Button
                  block
                  type="primary"
                  icon={calibrationStage === 1 ? <SaveOutlined /> : undefined}
                  loading={busy}
                  onClick={calibrationStage === 0
                    ? () => setCalibrationStage(1)
                    : saveCalibration}
                >
                  {calibrationStage === 0 ? '下一步：设置标尺' : '保存标定并继续'}
                </Button>
              </Space>
            </GridCol>
          </Row>
        </Card>
      )}

      {step === 2 && (
        <Card title="运行推荐分析方案">
          <Alert
            type="success"
            showIcon
            message={`${definition.name}分析适配器已就绪`}
            description={`核心指标：${definition.metrics.join('、')}`}
            style={{ marginBottom: 18 }}
          />
          <div style={{ maxWidth: 900 }}>
            <Card size="small" title="本次分析对象" style={{ marginBottom: 18 }}>
              <Descriptions column={1} size="small">
                <Descriptions.Item label="小鼠">
                  {primaryMouse?.mouse_id || '未关联小鼠'}
                </Descriptions.Item>
                <Descriptions.Item label="实验记录">
                  {experiment.name}
                </Descriptions.Item>
                <Descriptions.Item label="已分配视频">
                  {rows.length ? (
                    <Space wrap>
                      {rows.map(row => (
                        <Tag key={row.id}>
                          {row.phase ? `${row.phase} · ` : ''}{row.file_name}
                        </Tag>
                      ))}
                    </Space>
                  ) : '未找到可用视频'}
                </Descriptions.Item>
              </Descriptions>
            </Card>

            <Text strong>追踪数据来源</Text>
            <Radio.Group
              value={trackingMode}
              onChange={(event: RadioChangeEvent) => setTrackingMode(
                event.target.value as 'assigned_video' | 'uploaded_csv',
              )}
              optionType="button"
              buttonStyle="solid"
              style={{ display: 'block', margin: '8px 0 16px' }}
              options={[
                { value: 'assigned_video', label: '自动追踪已分配视频' },
                { value: 'uploaded_csv', label: '导入外部追踪结果' },
              ]}
            />

            {trackingMode === 'assigned_video' ? (
              <Card size="small" title="自动追踪设置">
                <Paragraph type="secondary">
                  系统将直接使用上方已分配视频和预处理掩膜生成运动轨迹，然后计算
                  {definition.name}指标。一般情况下可直接使用推荐值。
                </Paragraph>
                {!rows.length && (
                  <Alert
                    type="warning"
                    showIcon
                    message="当前实验记录没有可用于追踪的视频"
                    description="请返回视频预处理工作台，将视频产物分配到这条实验记录的必需输入槽位。"
                    style={{ marginBottom: 16 }}
                  />
                )}
                <Row gutter={[16, 14]}>
                  <GridCol xs={24} md={12}>
                    <Text strong>背景采样帧数</Text>
                    <Paragraph type="secondary" style={{ marginBottom: 6 }}>
                      用于建立静态背景；画面变化较多时可适当增加。
                    </Paragraph>
                    <InputNumber
                      aria-label="背景采样帧数"
                      min={10}
                      max={500}
                      value={trackingParams.background_samples}
                      onChange={value => setTrackingParams(current => ({
                        ...current, background_samples: Number(value || 100),
                      }))}
                      style={{ width: '100%' }}
                    />
                  </GridCol>
                  <GridCol xs={24} md={12}>
                    <Text strong>前景差异阈值</Text>
                    <Paragraph type="secondary" style={{ marginBottom: 6 }}>
                      数值越高越能忽略光照噪声，但可能漏掉对比度较低的小鼠。
                    </Paragraph>
                    <InputNumber
                      aria-label="前景差异阈值"
                      min={1}
                      max={255}
                      value={trackingParams.difference_threshold}
                      onChange={value => setTrackingParams(current => ({
                        ...current, difference_threshold: Number(value || 50),
                      }))}
                      style={{ width: '100%' }}
                    />
                  </GridCol>
                  <GridCol xs={24} md={12}>
                    <Text strong>最小目标面积（像素²）</Text>
                    <Paragraph type="secondary" style={{ marginBottom: 6 }}>
                      小于该面积的变化将作为噪点忽略。
                    </Paragraph>
                    <InputNumber
                      aria-label="最小目标面积"
                      min={0}
                      value={trackingParams.min_area_px}
                      onChange={value => setTrackingParams(current => ({
                        ...current, min_area_px: Number(value || 0),
                      }))}
                      style={{ width: '100%' }}
                    />
                  </GridCol>
                  <GridCol xs={24} md={12}>
                    <Text strong>最大目标面积（像素²）</Text>
                    <Paragraph type="secondary" style={{ marginBottom: 6 }}>
                      大于该面积的变化将视为阴影或大范围画面变化。
                    </Paragraph>
                    <InputNumber
                      aria-label="最大目标面积"
                      min={1}
                      value={trackingParams.max_area_px}
                      onChange={value => setTrackingParams(current => ({
                        ...current, max_area_px: Number(value || 2000),
                      }))}
                      style={{ width: '100%' }}
                    />
                  </GridCol>
                  <GridCol xs={24} md={12}>
                    <Text strong>相邻帧最大关联距离（像素）</Text>
                    <Paragraph type="secondary" style={{ marginBottom: 6 }}>
                      限制追踪目标在相邻帧间的合理位移，避免跳到远处反光或阴影。
                    </Paragraph>
                    <InputNumber
                      aria-label="相邻帧最大关联距离"
                      min={1}
                      value={trackingParams.max_link_distance_px}
                      onChange={value => setTrackingParams(current => ({
                        ...current, max_link_distance_px: Number(value || 45),
                      }))}
                      style={{ width: '100%' }}
                    />
                  </GridCol>
                  <GridCol xs={24} md={12}>
                    <Text strong>允许短暂丢失帧数</Text>
                    <Paragraph type="secondary" style={{ marginBottom: 6 }}>
                      鼠体短时未检出时保留连续目标；超过后允许重新捕获并触发跳点质控。
                    </Paragraph>
                    <InputNumber
                      aria-label="允许短暂丢失帧数"
                      min={0}
                      value={trackingParams.max_gap_frames}
                      onChange={value => setTrackingParams(current => ({
                        ...current, max_gap_frames: Number(value || 15),
                      }))}
                      style={{ width: '100%' }}
                    />
                  </GridCol>
                  <GridCol xs={24} md={12}>
                    <Text strong>鼠体碎片合并距离（像素）</Text>
                    <Paragraph type="secondary" style={{ marginBottom: 6 }}>
                      将距离很近的头部、躯干或尾部前景合并，避免同一只鼠内部发生假跳点。
                    </Paragraph>
                    <InputNumber
                      aria-label="鼠体碎片合并距离"
                      min={0}
                      value={trackingParams.component_merge_distance_px}
                      onChange={value => setTrackingParams(current => ({
                        ...current, component_merge_distance_px: Number(value || 0),
                      }))}
                      style={{ width: '100%' }}
                    />
                  </GridCol>
                  <GridCol xs={24} md={12}>
                    <Text strong>前景腐蚀次数</Text>
                    <Paragraph type="secondary" style={{ marginBottom: 6 }}>
                      用于去除细小噪声；数值过大会切断小鼠轮廓。
                    </Paragraph>
                    <InputNumber
                      aria-label="前景腐蚀次数"
                      min={0}
                      max={5}
                      value={trackingParams.erosion_iterations}
                      onChange={value => setTrackingParams(current => ({
                        ...current, erosion_iterations: Number(value || 0),
                      }))}
                      style={{ width: '100%' }}
                    />
                  </GridCol>
                  <GridCol xs={24} md={12}>
                    <Text strong>背景模型</Text>
                    <Paragraph type="secondary" style={{ marginBottom: 6 }}>
                      默认均值适合当前装置；中值可用于背景稳定且目标持续移动的视频。
                    </Paragraph>
                    <Select
                      aria-label="背景模型"
                      value={trackingParams.background_method}
                      options={[
                        { value: 'mean', label: '均值背景（推荐）' },
                        { value: 'median', label: '中值背景' },
                        { value: 'bright_percentile', label: '亮背景百分位（黑鼠/亮装置）' },
                      ]}
                      onChange={value => setTrackingParams(current => ({
                        ...current, background_method: value,
                      }))}
                      style={{ width: '100%' }}
                    />
                  </GridCol>
                </Row>
                <Alert
                  type={forceTrackingRerun ? 'warning' : 'info'}
                  showIcon
                  style={{ marginTop: 16 }}
                  message={forceTrackingRerun
                    ? '本次将完全重新追踪，忽略同参数轨迹缓存'
                    : '默认复用相同参数的已验证轨迹缓存'}
                  description={forceTrackingRerun
                    ? '将生成新的轨迹产物和新的分析版本，适用于测试追踪稳定性或排查异常。'
                    : '修改参数、输入视频或标定后会自动生成新的轨迹；仅重算指标请使用结果页的专用操作。'}
                  action={(
                    <Switch
                      aria-label="完全重新追踪"
                      checked={forceTrackingRerun}
                      onChange={setForceTrackingRerun}
                      checkedChildren="完全重跑"
                      unCheckedChildren="复用缓存"
                    />
                  )}
                />
              </Card>
            ) : (
              <Card size="small" title="导入外部追踪结果">
                <Alert
                  type="info"
                  showIcon
                  message="仅在已经使用其他软件完成追踪时使用"
                  description="CSV 必须包含 X、Y 两列。文件内容会写入本次分析，不需要输入本机路径。"
                  style={{ marginBottom: 16 }}
                />
                {definition.tracking_shape === 'phased'
                  ? definition.phases.map(phase => (
                    <Space key={phase} style={{ display: 'flex', marginBottom: 12 }}>
                      <Text style={{ width: 140 }}>{phaseLabel(phase)}</Text>
                      <Upload
                        accept=".csv,text/csv"
                        showUploadList={false}
                        beforeUpload={async (file: File) => {
                          try {
                            const parsed = parseTrackingCsv(await file.text())
                            setPhaseTrackingData(current => ({ ...current, [phase]: parsed }))
                            setTrackingFiles(current => ({ ...current, [phase]: file.name }))
                            message.success(`${phase} 追踪结果已读取`)
                          } catch (error: any) {
                            message.error(error?.message || '无法读取追踪 CSV')
                          }
                          return false
                        }}
                      >
                        <Button icon={<UploadOutlined />}>选择 CSV 文件</Button>
                      </Upload>
                      <Text type={trackingFiles[phase] ? 'success' : 'secondary'}>
                        {trackingFiles[phase] || '尚未选择'}
                      </Text>
                    </Space>
                  ))
                  : (
                    <Space>
                      <Upload
                        accept=".csv,text/csv"
                        showUploadList={false}
                        beforeUpload={async (file: File) => {
                          try {
                            setTrackingData(parseTrackingCsv(await file.text()))
                            setTrackingFiles({ test: file.name })
                            message.success('追踪结果已读取')
                          } catch (error: any) {
                            message.error(error?.message || '无法读取追踪 CSV')
                          }
                          return false
                        }}
                      >
                        <Button icon={<UploadOutlined />}>选择追踪 CSV</Button>
                      </Upload>
                      <Text type={trackingFiles.test ? 'success' : 'secondary'}>
                        {trackingFiles.test || '尚未选择文件'}
                      </Text>
                    </Space>
                  )}
              </Card>
            )}
            {busy && (
              <Alert
                type="info"
                showIcon
                message={trackingMode === 'assigned_video' ? '正在提交后台分析任务' : '正在计算行为学指标'}
                description={trackingMode === 'assigned_video'
                  ? '提交成功后可以切换小鼠或页面，任务状态会自动恢复。'
                  : '外部追踪结果只需计算指标，通常会很快完成。'}
                style={{ marginTop: 18 }}
              />
            )}
            {analysisJob && (
              <Alert
                type={analysisJob.status === 'failed'
                  ? 'error'
                  : analysisJob.status === 'canceled' ? 'warning' : 'info'}
                showIcon
                style={{ marginTop: 18 }}
                message={ANALYSIS_STAGE_LABELS[analysisJob.current_stage]
                  || ANALYSIS_STAGE_LABELS[analysisJob.status]
                  || '后台分析'}
                description={(
                  <Space direction="vertical" style={{ width: '100%' }}>
                    <Progress
                      percent={analysisJob.progress}
                      status={analysisJob.status === 'failed'
                        ? 'exception'
                        : analysisJob.status === 'completed' ? 'success' : 'active'}
                    />
                    {['queued', 'running', 'tracking', 'analyzing'].includes(
                      analysisJob.status,
                    ) && (
                      <Space wrap>
                        <Text type="secondary">
                          任务 #{analysisJob.id} 归属于当前小鼠实验记录；离开此页面后仍会继续。
                        </Text>
                        <Button
                          danger
                          size="small"
                          icon={<StopOutlined />}
                          onClick={cancelAnalysis}
                        >
                          终止分析
                        </Button>
                      </Space>
                    )}
                  </Space>
                )}
              />
            )}
            <Button
              type="primary"
              icon={<PlayCircleOutlined />}
              loading={busy}
              disabled={
                (trackingMode === 'assigned_video' && !rows.length)
                || Boolean(analysisJob && ['queued', 'running', 'tracking', 'analyzing'].includes(
                  analysisJob.status,
                ))
              }
              onClick={analyze}
              style={{ marginTop: 18 }}
            >
              {trackingMode === 'assigned_video' ? '开始自动追踪并分析' : '使用追踪结果开始分析'}
            </Button>
          </div>
        </Card>
      )}

      {step === 3 && (
        <Card title="轨迹预览与质量检查">
          <Alert
            type="info"
            showIcon
            message="分析结果已经保存，轨迹预览不会阻断后续流程"
            description="播放或拖动时间轴检查轨迹质量。若发现明显异常，可返回调整参数并重新运行；新版本会自动替换当前结果，旧版本保留在审计记录中。"
            style={{ marginBottom: 18 }}
          />
          {displayedAnalysis ? (
            <Row gutter={20}>
              <GridCol xs={24} lg={16}>
                <Card
                  size="small"
                  title={`${displayedAnalysis.subject_label} · 动态轨迹预览`}
                  extra={(
                    <Select
                      aria-label="查看分析版本"
                      value={String(displayedAnalysis.id)}
                      options={analysisVersionOptions}
                      onChange={value => setSelectedAnalysisId(String(value))}
                      style={{ minWidth: 250 }}
                    />
                  )}
                >
                  {hasDisplayedTracking ? (
                    <TrajectoryReviewPlayer
                      experimentId={experiment.id}
                      analysisId={displayedAnalysis.id}
                      onCorrectionSaved={async next => {
                        setAnalysis(next)
                        setResults(await getWorkflowResults(experiment.id))
                        setSelectedAnalysisId(String(next.id))
                        setStep(3)
                        setMaxReachableStep(current => Math.max(current, 4))
                      }}
                    />
                  ) : (
                    <Alert
                      type="warning"
                      showIcon
                      message="历史指标结果已恢复，但原始轨迹载体不可用"
                      description="该版本仍可用于指标查看、统计与绘图；由于历史结果没有可回指的轨迹文件，当前页面不生成伪造的轨迹预览。"
                    />
                  )}
                </Card>
              </GridCol>
              <GridCol xs={24} lg={8}>
                <Space direction="vertical" size="middle" style={{ width: '100%' }}>
                  <Descriptions column={1} size="small" bordered>
                    <Descriptions.Item label="小鼠">
                      {displayedAnalysis.subject_label}
                    </Descriptions.Item>
                    <Descriptions.Item label="范式">
                      {definition.name}
                    </Descriptions.Item>
                    <Descriptions.Item label="输入槽位">
                      {(displayedAnalysis.observation_unit_ids || []).length} 个
                    </Descriptions.Item>
                    <Descriptions.Item label="结果状态">
                      <Tag color="green">已保存并可用于绘图</Tag>
                    </Descriptions.Item>
                    <Descriptions.Item label="运行时间">
                      {displayedAnalysis.created_at
                        ? dayjs(displayedAnalysis.created_at).format('YYYY-MM-DD HH:mm:ss')
                        : '未记录'}
                    </Descriptions.Item>
                    <Descriptions.Item label="分析版本">
                      v{displayedAnalysis.analysis_revision || analyses.length}
                    </Descriptions.Item>
                    <Descriptions.Item label="轨迹质控">
                      {otherReviews.length
                        ? <Tag color="orange">发现 {otherReviews.length} 类提示</Tag>
                        : <Tag color="green">未发现明显异常</Tag>}
                    </Descriptions.Item>
                  </Descriptions>
                  <Button type="primary" block onClick={() => setStep(4)}>
                    查看分析结果
                  </Button>
                  <Button block onClick={() => setStep(2)}>
                    调整参数并重新运行
                  </Button>
                </Space>
              </GridCol>
            </Row>
          ) : (
            <Empty description="尚未生成可预览的轨迹" />
          )}
          {!!otherReviews.length && (
            <Card size="small" title="自动质控提示（不阻断结果）" style={{ marginTop: 18 }}>
              <Space direction="vertical" style={{ width: '100%' }}>
                {otherReviews.map((event: any) => (
                  event.type === 'tracking_jump' ? (
                    <Alert
                      key={event.id}
                      type="warning"
                      showIcon
                      message={`检测到 ${event.value?.jump_count || 0} 个轨迹跳点`}
                      description={
                        `最大相邻位移 ${Number(event.value?.max_step_cm || 0).toFixed(2)} cm；`
                        + '复核图中的红线表示被系统判定为不符合运动连续性的片段。'
                      }
                    />
                  ) : (
                    <Space
                      key={event.id}
                      style={{ width: '100%', justifyContent: 'space-between' }}
                    >
                      <Text>{event.subject_label} · {event.field}</Text>
                      <Tag color="orange">质量提示</Tag>
                    </Space>
                  )
                ))}
              </Space>
            </Card>
          )}
        </Card>
      )}

      {step === 4 && (
        <Card
          title={`${definition.name}分析结果`}
          extra={resultAnalysis && (
            <Select
              aria-label="查看分析版本"
              value={String(resultAnalysis.id)}
              options={analysisVersionOptions}
              onChange={value => setSelectedAnalysisId(String(value))}
              style={{ minWidth: 250 }}
            />
          )}
        >
          {!resultAnalysis ? (
            <Empty description="尚无可用的分析结果" />
          ) : (
            <>
              <Alert
                type="success"
                showIcon
                message="分析结果已保存，可继续统计绘图"
                description={
                  `小鼠 ${resultAnalysis.subject_label} · `
                  + `运行时间 ${resultAnalysis.created_at ? dayjs(resultAnalysis.created_at).format('YYYY-MM-DD HH:mm:ss') : '未记录'} · `
                  + `分析版本 v${resultAnalysis.analysis_revision || analyses.length} · `
                  + `${resultAnalysis.is_latest_revision === false ? '历史版本' : '当前最新结果'}。`
                }
                style={{ marginBottom: 18 }}
              />
              {definition.code === '3CT' && (
                <Card
                  size="small"
                  title="社交侧与指标重新计算"
                  style={{ marginBottom: 18 }}
                >
                  <Alert
                    type={resultAnalysis.indicators?.social_side_trajectory_check === 'supports_opposite'
                      ? 'warning' : 'info'}
                    showIcon
                    message={
                      resultAnalysis.indicators?.social_side_trajectory_check === 'supports_opposite'
                        ? '阶段 2 和阶段 3 的轨迹均提示左右侧可能标反'
                        : resultAnalysis.indicators?.social_side_trajectory_check === 'supports_configured'
                          ? '两阶段轨迹偏好与当前侧别一致'
                          : '仅凭轨迹无法可靠判断社交侧'
                    }
                    description="社交侧是实验布置信息。负指数可以提示检查，但也可能来自真实的侧偏或较低社交偏好，因此系统不会仅凭指标自动翻转。切换侧别只重新计算 SI、NPI 和左右区域指标，不会重新追踪视频。"
                    style={{ marginBottom: 14 }}
                  />
                  <Space wrap>
                    <Text strong>本结果使用的社交侧：</Text>
                    <Tag color="blue">{usedSocialSide === 'left' ? '左侧' : '右侧'}</Tag>
                    <Radio.Group
                      optionType="button"
                      buttonStyle="solid"
                      value={resultSocialSide}
                      onChange={(event: RadioChangeEvent) => (
                        setResultSocialSide(event.target.value as 'left' | 'right')
                      )}
                      options={[
                        { value: 'left', label: '左侧为社交侧' },
                        { value: 'right', label: '右侧为社交侧' },
                      ]}
                    />
                    <Button
                      type="primary"
                      loading={recalculatingSide}
                      disabled={resultSocialSide === usedSocialSide}
                      onClick={recalculateSocialSide}
                    >
                      复用轨迹并生成新结果版本
                    </Button>
                  </Space>
                </Card>
              )}
              <Row gutter={[14, 14]} style={{ marginBottom: 20 }}>
                {definition.metrics.slice(0, 4).map(metric => {
                  const meta = METRIC_META[metric] || { label: metric }
                  return (
                    <GridCol xs={12} lg={6} key={metric}>
                      <Card size="small">
                        <Statistic
                          title={meta.label}
                          value={Number(resultAnalysis.indicators?.[metric] || 0)}
                          precision={2}
                          suffix={meta.unit}
                        />
                      </Card>
                    </GridCol>
                  )
                })}
              </Row>
              <Row gutter={[20, 20]} className="result-visualizations">
                <GridCol xs={24} lg={12}>
                  <Card size="small" title="完整静态轨迹">
                    <img
                      src={hasDisplayedTracking ? resultTrajectoryUrl : ''}
                      style={{ display: hasDisplayedTracking ? undefined : 'none' }}
                      alt="最终分析轨迹图"
                    />
                    {!hasDisplayedTracking && (
                      <Alert
                        type="warning"
                        showIcon
                        message="该历史版本没有可用轨迹文件"
                        description="指标结果已从正式结果表恢复，轨迹预览与热图需要原始追踪 CSV。"
                      />
                    )}
                    <Space wrap style={{ marginTop: 12 }}>
                      <Tag color={resultAnalysis.is_latest_revision === false ? 'orange' : 'green'}>
                        {resultAnalysis.is_latest_revision === false ? '历史分析版本' : '当前分析版本'}
                      </Tag>
                      <Tag>
                        运行于 {resultAnalysis.created_at
                          ? dayjs(resultAnalysis.created_at).format('YYYY-MM-DD HH:mm:ss')
                          : '未记录'}
                      </Tag>
                      <Tag color={resultAnalysis.is_latest_revision === false ? 'orange' : 'blue'}>
                        v{resultAnalysis.analysis_revision || analyses.length}
                        {resultAnalysis.is_latest_revision === false ? ' · 历史' : ' · 最新'}
                      </Tag>
                      {resultAnalysis.tracking_qc?.status === 'warning' ? (
                        <Tag color="orange">
                          检测到 {resultAnalysis.tracking_qc.jump_count} 个跳点
                        </Tag>
                      ) : (
                        <Tag color="green">未检测到轨迹跳点</Tag>
                      )}
                      <Tag>分析版本已保存</Tag>
                    </Space>
                    {resultAnalysis.tracking_qc?.status === 'warning' && (
                      <Paragraph type="secondary" style={{ margin: '10px 0 0' }}>
                        红色轨迹段为系统检测到的跳点，不计为自动修复；结果使用前应结合原视频确认。
                      </Paragraph>
                    )}
                  </Card>
                </GridCol>
                <GridCol xs={24} lg={12}>
                  <Card size="small" title="活动热度图">
                    <img
                      src={hasDisplayedTracking ? resultHeatmapUrl : ''}
                      alt="活动位置热度图"
                      style={{ display: hasDisplayedTracking ? undefined : 'none' }}
                    />
                    {!hasDisplayedTracking && (
                      <Alert
                        type="warning"
                        showIcon
                        message="暂无可生成的热图"
                        description="当前版本只恢复了正式指标数据。"
                      />
                    )}
                    <Paragraph type="secondary" style={{ margin: '12px 0 0' }}>
                      暖色表示停留密度较高。热度图使用当前轨迹生成，断轨区间不会被自动补线。
                    </Paragraph>
                  </Card>
                </GridCol>
                <GridCol xs={24}>
                  <Card size="small" title="全部分析指标">
                    <Table
                      size="small"
                      pagination={false}
                      rowKey="key"
                      dataSource={definition.metrics.map(metric => ({
                        key: metric,
                        metric,
                        value: resultAnalysis.indicators?.[metric],
                      }))}
                      columns={[
                        {
                          title: '指标',
                          dataIndex: 'metric',
                          render: (metric: string) => (
                            <Space direction="vertical" size={0}>
                              <Text>{METRIC_META[metric]?.label || metric}</Text>
                              <Text type="secondary">{metric}</Text>
                            </Space>
                          ),
                        },
                        {
                          title: '结果',
                          dataIndex: 'value',
                          align: 'right',
                          render: (value: unknown, row: any) => (
                            <Text strong>
                              {metricDisplay(row.metric, value)}
                              {METRIC_META[row.metric]?.unit
                                ? ` ${METRIC_META[row.metric].unit}`
                                : ''}
                            </Text>
                          ),
                        },
                      ]}
                    />
                  </Card>
                </GridCol>
              </Row>
              <Space style={{ marginTop: 20 }}>
                <Button onClick={() => setStep(2)}>使用新参数重新分析</Button>
                <Button type="primary" onClick={onPlot}>
                  进入统计分析与绘图
                </Button>
              </Space>
            </>
          )}
        </Card>
      )}
    </div>
  )
}
