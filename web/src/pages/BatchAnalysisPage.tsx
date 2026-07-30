import { useEffect, useMemo, useRef, useState, type ComponentType } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Alert, Button, Card, Checkbox, Col, Empty, InputNumber, Progress, Row, Select, Space,
  Statistic, Switch, Table, Tag, Typography, message,
} from 'antd'
import {
  CheckCircleOutlined, DownloadOutlined, ExperimentOutlined, PlayCircleOutlined,
  ReloadOutlined, SaveOutlined, SettingOutlined, WarningOutlined,
} from '@ant-design/icons'
import { listProjects, type Project } from '../api/projects'
import { listProjectExperimentRecords } from '../api/experiments'
import type { MouseExperimentRecord } from '../api/mice'
import {
  applyBatchWorkflowConfiguration, getExperimentReadiness, getWorkflow,
} from '../api/workflows'
import { downloadResults } from '../api/pipelines'
import {
  cancelAnalysisBatch, createAnalysisBatch, getActiveAnalysisJob,
  getAnalysisBatch, getComputeCapabilities, retryAnalysisBatch,
  startAnalysisBatch, type AnalysisBatch,
} from '../api/analysisBatches'

const GridCol = Col as ComponentType<any>
const { Title, Paragraph, Text } = Typography

type PreflightStatus =
  | 'checking'
  | 'ready'
  | 'missing_inputs'
  | 'missing_calibration'
  | 'already_accepted'
  | 'review_pending'
  | 'completed'
  | 'running'
  | 'failed'

interface BatchRecord extends MouseExperimentRecord {
  preflight: PreflightStatus
  detail: string
  progress: number
  analysisId?: string
}

interface BatchSubject {
  mouse_db_id: number
  mouse_id: string
  records: BatchRecord[]
  readyRecords: BatchRecord[]
  configurableRecords: BatchRecord[]
}

const STATUS_META: Record<PreflightStatus, { label: string; color: string }> = {
  checking: { label: '检查中', color: 'processing' },
  ready: { label: '可运行', color: 'green' },
  missing_inputs: { label: '缺少输入', color: 'orange' },
  missing_calibration: { label: '缺少标定', color: 'orange' },
  already_accepted: { label: '已有正式结果', color: 'default' },
  review_pending: { label: '等待人工复核', color: 'blue' },
  completed: { label: '分析完成', color: 'green' },
  running: { label: '正在分析', color: 'processing' },
  failed: { label: '失败', color: 'red' },
}

export default function BatchAnalysisPage() {
  const navigate = useNavigate()
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState<number>()
  const [rows, setRows] = useState<BatchRecord[]>([])
  const [paradigm, setParadigm] = useState<string>()
  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const selectionParadigmRef = useRef<string>()
  const [includeAccepted, setIncludeAccepted] = useState(false)
  const [loading, setLoading] = useState(false)
  const [running, setRunning] = useState(false)
  const [activeBatchId, setActiveBatchId] = useState<number>()
  const [latestBatch, setLatestBatch] = useState<AnalysisBatch>()
  const [capabilities, setCapabilities] = useState<{
    cuda_available: boolean
    recommended_backend: 'auto' | 'cpu_opencv' | 'cuda_opencv'
  }>()
  const [workflowMap, setWorkflowMap] = useState<Record<number, any>>({})
  const [sourceRecordId, setSourceRecordId] = useState<number>()
  const [planParadigm, setPlanParadigm] = useState('')
  const [configurationAppliedAt, setConfigurationAppliedAt] = useState('')
  const [applyingConfiguration, setApplyingConfiguration] = useState(false)
  const [trackingPlan, setTrackingPlan] = useState<Record<string, number | string>>({})

  useEffect(() => {
    listProjects().then(setProjects).catch(() => message.error('无法加载项目'))
    getComputeCapabilities().then(setCapabilities).catch(() => undefined)
  }, [])

  const preflight = async (targetProjectId = projectId) => {
    if (!targetProjectId) return
    setLoading(true)
    try {
      const records = await listProjectExperimentRecords(targetProjectId)
      const workflowEntries = await Promise.all(
        Array.from(new Set(records.map(item => item.experiment_id))).map(async id => (
          [id, await getWorkflow(id)] as const
        )),
      )
      const workflowMap = new Map(workflowEntries)
      setWorkflowMap(Object.fromEntries(workflowEntries))
      const checked = await Promise.all(records.map(async record => {
        const workflow = workflowMap.get(record.experiment_id) || {}
        if (record.status === 'running') {
          return { ...record, preflight: 'running', detail: '该实验记录正在其他任务中运行', progress: 0 }
        }
        if (
          (record.status === 'review_pending' || workflow.state === 'review_pending')
          && !includeAccepted
        ) {
          return { ...record, preflight: 'completed', detail: '已有分析结果，可查看轨迹预览', progress: 100 }
        }
        if (record.has_result && !includeAccepted) {
          return { ...record, preflight: 'already_accepted', detail: '默认跳过；开启重新分析后可再次运行', progress: 100 }
        }
        const readiness = await getExperimentReadiness(
          record.experiment_id, record.mouse_db_id,
        )
        if (!readiness.ready) {
          const missing = readiness.missing_slots.map(item => item.label).join('、')
          return {
            ...record,
            preflight: 'missing_inputs',
            detail: missing ? `缺少：${missing}` : '输入槽位存在冲突',
            progress: 0,
          }
        }
        const calibrations = workflow.calibrations || {}
        const hasCalibration = Boolean(
          calibrations.experiment
          || calibrations[record.mouse_id]
          || Object.keys(calibrations).length,
        )
        if (!hasCalibration) {
          return {
            ...record,
            preflight: 'missing_calibration',
            detail: '请先完成装置区域和比例标尺设置',
            progress: 0,
          }
        }
        return {
          ...record,
          preflight: 'ready',
          detail: includeAccepted && record.has_result ? '将创建新的分析版本' : '输入和标定完整',
          progress: 0,
        }
      })) as BatchRecord[]
      const activeJobs = await Promise.all(
        records.map(record => (
          getActiveAnalysisJob(record.id).catch(() => null)
        )),
      )
      const activeByRecord = new Map(
        activeJobs.filter(Boolean).map(job => [job!.experiment_record_id, job!]),
      )
      const active = activeJobs.find(Boolean)
      const withActiveJobs = checked.map(record => {
        const job = activeByRecord.get(record.id)
        if (!job) return record
        return {
          ...record,
          preflight: 'running' as const,
          detail: job.current_stage || '后台分析正在运行',
          progress: job.progress,
          analysisId: job.analysis_id || undefined,
        }
      })
      if (active) {
        setActiveBatchId(active.batch_id)
        setRunning(true)
      }
      setRows(withActiveJobs)
      const nextParadigm = paradigm || checked[0]?.paradigm
      setParadigm(nextParadigm)
      setSelectedIds(Array.from(new Set(
        checked.filter(item => item.paradigm === nextParadigm && item.preflight === 'ready')
          .map(item => item.mouse_db_id),
      )))
    } catch (error: any) {
      message.error(error?.response?.data?.detail?.message || error?.response?.data?.detail || '批量预检失败')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectId) preflight(projectId)
  }, [projectId, includeAccepted])

  const selectedRows = useMemo(
    () => rows.filter(item => (
      item.paradigm === paradigm
      && selectedIds.includes(item.mouse_db_id)
      && item.preflight === 'ready'
    )),
    [rows, selectedIds, paradigm],
  )
  const selectedScopeRows = useMemo(
    () => rows.filter(item => (
      item.paradigm === paradigm
      && selectedIds.includes(item.mouse_db_id)
      && ['ready', 'missing_calibration'].includes(item.preflight)
    )),
    [rows, selectedIds, paradigm],
  )
  const visibleRows = useMemo(
    () => rows.filter(item => !paradigm || item.paradigm === paradigm),
    [rows, paradigm],
  )
  const subjects = useMemo(() => {
    const grouped = new Map<number, BatchSubject>()
    visibleRows.forEach(record => {
      const target = grouped.get(record.mouse_db_id) || {
        mouse_db_id: record.mouse_db_id,
        mouse_id: record.mouse_id,
        records: [],
        readyRecords: [],
        configurableRecords: [],
      }
      target.records.push(record)
      if (record.preflight === 'ready') target.readyRecords.push(record)
      if (['ready', 'missing_calibration'].includes(record.preflight)) {
        target.configurableRecords.push(record)
      }
      grouped.set(record.mouse_db_id, target)
    })
    return Array.from(grouped.values())
  }, [visibleRows])

  const selectableSubjectIds = useMemo(
    () => subjects.filter(item => item.configurableRecords.length > 0).map(item => item.mouse_db_id),
    [subjects],
  )
  const allSelectableSubjectsSelected = selectableSubjectIds.length > 0
    && selectableSubjectIds.every(id => selectedIds.includes(id))
  const someSelectableSubjectsSelected = selectableSubjectIds.some(id => selectedIds.includes(id))

  useEffect(() => {
    if (!paradigm) return
    const selectableIds = Array.from(new Set(rows.filter(item => (
      item.paradigm === paradigm
      && ['ready', 'missing_calibration'].includes(item.preflight)
    )).map(item => item.mouse_db_id)))
    setSelectedIds(current => {
      if (selectionParadigmRef.current !== paradigm) {
        selectionParadigmRef.current = paradigm
        return selectableIds
      }
      // Preflight polling must never replace the user's explicit selection.
      return current.filter(id => selectableIds.includes(id))
    })
    const paradigmRows = rows.filter(item => item.paradigm === paradigm)
    const calibrated = paradigmRows.find(item => {
      const calibrations = workflowMap[item.experiment_id]?.calibrations || {}
      return Boolean(calibrations.experiment || Object.keys(calibrations).length)
    })
    setSourceRecordId(calibrated?.id || paradigmRows[0]?.id)
    if (planParadigm !== paradigm) {
      const definition = workflowMap[paradigmRows[0]?.experiment_id]?.definition
      setTrackingPlan({ ...(definition?.tracking_defaults || {}) })
      setPlanParadigm(paradigm)
      setConfigurationAppliedAt('')
    }
  }, [paradigm, rows, workflowMap, planParadigm])

  const readyCount = visibleRows.filter(item => item.preflight === 'ready').length
  const blockedCount = visibleRows.filter(item => (
    item.preflight === 'missing_inputs' || item.preflight === 'missing_calibration'
  )).length
  const skippedCount = visibleRows.length - readyCount - blockedCount
  const finishedCount = visibleRows.filter(item => item.preflight === 'completed').length

  const applyConfiguration = async () => {
    if (!sourceRecordId || !selectedScopeRows.length) {
      message.warning('请选择代表记录和需要应用配置的小鼠')
      return
    }
    const source = rows.find(item => item.id === sourceRecordId)
    if (!source) return
    setApplyingConfiguration(true)
    try {
      const result = await applyBatchWorkflowConfiguration({
        source_experiment_id: source.experiment_id,
        target_record_ids: selectedScopeRows.map(item => item.id),
        apply_calibration: paradigm !== 'BARNES',
        tracking_params: trackingPlan,
        analysis_params: {},
      })
      setConfigurationAppliedAt(result.applied_at)
      message.success(
        `已将代表记录配置应用到 ${result.target_record_count} 条记录`,
      )
      await preflight()
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '批量应用配置失败')
    } finally {
      setApplyingConfiguration(false)
    }
  }

  const exportBatchResults = async (format: 'wide' | 'tidy') => {
    const resultRecords = visibleRows.filter(item => (
      selectedIds.includes(item.mouse_db_id)
      && (item.has_result || ['completed', 'already_accepted'].includes(item.preflight))
    ))
    const experimentIds = Array.from(new Set(resultRecords.map(item => item.experiment_id)))
    if (!experimentIds.length) {
      message.warning('当前所选小鼠还没有可导出的正式分析结果')
      return
    }
    try {
      const blob = await downloadResults(experimentIds, format, selectedIds)
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `mousetrack-${paradigm}-${format}.csv`
      anchor.click()
      URL.revokeObjectURL(url)
      message.success('正式分析结果已导出')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '结果导出失败')
    }
  }

  const runBatch = async () => {
    if (!selectedRows.length) return message.warning('没有选中可运行的实验记录')
    setRunning(true)
    try {
      const batch = await createAnalysisBatch({
        project_id: projectId!,
        record_ids: selectedRows.map(item => item.id),
        name: `批量分析 ${new Date().toISOString().slice(0, 10)}`,
        requested_backend: capabilities?.recommended_backend || 'auto',
        resource_profile: 'balanced',
        settings_snapshot: {
          source: 'batch-analysis-center',
          tracking_params: trackingPlan,
          analysis_params: {},
        },
      })
      setLatestBatch(batch)
      setActiveBatchId(batch.id)
      setRows(current => current.map(item => (
        selectedRows.some(record => record.id === item.id)
          ? {
              ...item,
              preflight: 'running',
              detail: '已进入后台队列',
              progress: 0,
            }
          : item
      )))
      await startAnalysisBatch(batch.id)
      message.success('批量任务已转入后台；离开页面不会终止分析')
    } catch (error: any) {
      setRunning(false)
      setActiveBatchId(undefined)
      message.error(error?.response?.data?.detail || '无法创建批量分析计划')
    }
  }

  useEffect(() => {
    if (!activeBatchId) return
    let disposed = false
    let timer: ReturnType<typeof setTimeout>
    const poll = async () => {
      try {
        const batch = await getAnalysisBatch(activeBatchId)
        if (disposed) return
        setLatestBatch(batch)
        const jobByRecord = new Map(
          batch.jobs.map(job => [job.experiment_record_id, job]),
        )
        setRows(current => current.map(record => {
          const job = jobByRecord.get(record.id)
          if (!job) return record
          if (job.status === 'completed') {
            return {
              ...record,
              preflight: 'completed',
              detail: '分析完成，结果已保存；可按需查看轨迹',
              progress: 100,
              analysisId: job.analysis_id || undefined,
            }
          }
          if (job.status === 'failed' || job.status === 'canceled') {
            return {
              ...record,
              preflight: 'failed',
              detail: job.status === 'canceled'
                ? '任务已由用户终止'
                : job.error_message || '分析失败',
              progress: job.progress,
            }
          }
          return {
            ...record,
            preflight: 'running',
            detail: job.current_stage || '后台分析正在运行',
            progress: job.progress,
          }
        }))
        const terminal = batch.jobs.every(job => (
          ['completed', 'failed', 'canceled'].includes(job.status)
        ))
        if (terminal) {
          setRunning(false)
          setActiveBatchId(undefined)
          if (batch.jobs.some(job => job.status === 'failed')) {
            message.warning('批量任务已结束，部分记录失败，可点击重试失败任务')
          } else if (batch.jobs.some(job => job.status === 'canceled')) {
            message.info('批量任务已终止')
          } else {
            message.success('本批任务已运行完毕；结果已保存并可用于绘图')
          }
          return
        }
      } catch {
        if (!disposed) message.error('无法读取后台批量任务状态')
      }
      if (!disposed) timer = setTimeout(poll, 500)
    }
    void poll()
    return () => {
      disposed = true
      clearTimeout(timer)
    }
  }, [activeBatchId])

  const cancelBatch = async () => {
    if (!activeBatchId) return
    try {
      await cancelAnalysisBatch(activeBatchId)
      message.info('已提交终止请求，正在等待安全检查点')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '无法终止批量任务')
    }
  }

  const retryFailed = async () => {
    if (!latestBatch) return
    try {
      const batch = await retryAnalysisBatch(latestBatch.id)
      setLatestBatch(batch)
      setActiveBatchId(batch.id)
      setRunning(true)
      message.success('失败任务已重新进入后台队列')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '无法重试失败任务')
    }
  }

  return (
    <div className="batch-analysis-workspace">
      <Title level={4}>批量分析中心</Title>
      <Paragraph type="secondary">
        选择项目和小鼠实验记录后，系统按每个范式的推荐参数提交后台追踪和分析。
        分析成功后结果会立即保存；轨迹预览用于质量检查，不阻断批量处理和绘图。
      </Paragraph>
      <Card style={{ marginBottom: 16 }}>
        <Space wrap>
          <Text strong>目标项目</Text>
          <Select
            aria-label="批量分析目标项目"
            value={projectId}
            style={{ width: 260 }}
            placeholder="选择项目"
            options={projects.map(item => ({ value: item.id, label: item.name }))}
            onChange={setProjectId}
          />
          <Text strong>实验类型</Text>
          <Select
            aria-label="批量分析实验类型"
            value={paradigm}
            style={{ width: 210 }}
            placeholder="先选择实验类型"
            disabled={!projectId}
            options={Array.from(new Set(rows.map(item => item.paradigm))).map(value => ({
              value,
              label: value,
            }))}
            onChange={setParadigm}
          />
          <Space>
            <Switch
              aria-label="重新分析已有结果"
              checked={includeAccepted}
              onChange={setIncludeAccepted}
            />
            <Text>重新分析已有正式结果</Text>
          </Space>
          <Button
            icon={<ReloadOutlined />}
            loading={loading}
            disabled={!projectId}
            onClick={() => preflight()}
          >
            重新预检
          </Button>
        </Space>
      </Card>

      {projectId && paradigm && (
        <Card
          title="批量标定与分析方案"
          extra={configurationAppliedAt && <Tag color="green">本批配置已应用</Tag>}
          style={{ marginBottom: 16 }}
        >
          <Alert
            type="info"
            showIcon
            message="先配置一条代表记录，再将同一装置标定和分析方案应用到本批次"
            description="装置位置、拍摄机位和视频分辨率必须一致。系统会为每个目标实验保存配置副本和应用时间，后续修改代表记录不会静默改变已应用的批次。"
            style={{ marginBottom: 14 }}
          />
          {paradigm === 'BARNES' && (
            <Alert
              type="warning"
              showIcon
              message="Barnes 仅共享追踪方案，不整套复制标定"
              description="每只小鼠的目标逃生洞可能不同，目标洞仍需逐鼠确认。"
              style={{ marginBottom: 14 }}
            />
          )}
          <Space wrap style={{ marginBottom: 16 }}>
            <Text strong>代表记录</Text>
            <Select
              aria-label="批量配置代表记录"
              value={sourceRecordId}
              onChange={setSourceRecordId}
              style={{ width: 320 }}
              options={visibleRows.map(item => ({
                value: item.id,
                label: `${item.mouse_id} · ${item.experiment_name} · 第 ${item.repeat_number} 次`,
              }))}
            />
            <Button
              icon={<SettingOutlined />}
              disabled={!sourceRecordId}
              onClick={() => {
                const source = rows.find(item => item.id === sourceRecordId)
                if (source) navigate(
                  `/workspace/${source.experiment_id}?record_id=${source.id}&return_to=batch`,
                )
              }}
            >
              打开代表记录配置标定
            </Button>
          </Space>
          <Card size="small" title="统一追踪与分析参数" style={{ marginBottom: 14 }}>
            <Row gutter={[12, 12]}>
              {[
                ['background_samples', '背景采样帧数', 5, 1000],
                ['difference_threshold', '前景差异阈值', 1, 255],
                ['min_area_px', '最小目标面积', 0, 100000],
                ['max_area_px', '最大目标面积', 1, 1000000],
                ['max_link_distance_px', '相邻帧最大关联距离', 1, 10000],
                ['max_gap_frames', '允许短暂丢失帧数', 0, 10000],
                ['component_merge_distance_px', '鼠体碎片合并距离', 0, 10000],
                ['erosion_iterations', '前景腐蚀次数', 0, 5],
              ].map(([key, label, min, max]) => (
                <GridCol xs={24} md={12} lg={6} key={String(key)}>
                  <Text>{label}</Text>
                  <InputNumber
                    aria-label={String(label)}
                    min={Number(min)}
                    max={Number(max)}
                    value={Number(trackingPlan[String(key)] ?? 0)}
                    onChange={value => {
                      setTrackingPlan(current => ({
                        ...current,
                        [String(key)]: Number(value || 0),
                      }))
                      setConfigurationAppliedAt('')
                    }}
                    style={{ width: '100%', marginTop: 4 }}
                  />
                </GridCol>
              ))}
              <GridCol xs={24} md={12} lg={6}>
                <Text>背景模型</Text>
                <Select
                  aria-label="批量背景模型"
                  value={String(trackingPlan.background_method || 'mean')}
                  onChange={value => {
                    setTrackingPlan(current => ({ ...current, background_method: value }))
                    setConfigurationAppliedAt('')
                  }}
                  options={[
                    { value: 'mean', label: '均值背景' },
                    { value: 'median', label: '中值背景' },
                    { value: 'bright_percentile', label: '亮背景百分位' },
                  ]}
                  style={{ width: '100%', marginTop: 4 }}
                />
              </GridCol>
            </Row>
          </Card>
          <Space wrap>
            <Button
              type="primary"
              icon={<SaveOutlined />}
              loading={applyingConfiguration}
              disabled={!sourceRecordId || !selectedScopeRows.length}
              onClick={applyConfiguration}
            >
              一键应用至所选 {selectedScopeRows.length} 条记录
            </Button>
            <Text type="secondary">
              应用范围跟随下方小鼠勾选；缺少标定但视频输入完整的记录也可以先被选中。
            </Text>
          </Space>
        </Card>
      )}

      <Row gutter={[14, 14]} style={{ marginBottom: 16 }}>
        <GridCol xs={12} lg={6}><Card><Statistic title="可运行" value={readyCount} prefix={<CheckCircleOutlined />} /></Card></GridCol>
        <GridCol xs={12} lg={6}><Card><Statistic title="需要处理" value={blockedCount} prefix={<WarningOutlined />} /></Card></GridCol>
        <GridCol xs={12} lg={6}><Card><Statistic title="默认跳过" value={skippedCount} /></Card></GridCol>
        <GridCol xs={12} lg={6}><Card><Statistic title="已完成" value={finishedCount} /></Card></GridCol>
      </Row>

      {!projectId || !paradigm ? (
        <Empty description="请选择项目和实验类型以展开小鼠" />
      ) : (
        <Card
          title="逐鼠实验记录预检"
          extra={(
            <Space wrap>
              <Button
                onClick={() => setSelectedIds(subjects
                  .filter(item => item.configurableRecords.length > 0)
                  .map(item => item.mouse_db_id))}
              >
                选择全部可运行小鼠
              </Button>
              <Button onClick={() => setSelectedIds([])}>清空选择</Button>
              <Button
                icon={<DownloadOutlined />}
                disabled={!selectedIds.length}
                onClick={() => exportBatchResults('wide')}
              >
                导出宽表结果
              </Button>
              <Button
                icon={<DownloadOutlined />}
                disabled={!selectedIds.length}
                onClick={() => exportBatchResults('tidy')}
              >
                导出长表结果
              </Button>
              <Button
                type="primary"
                icon={<PlayCircleOutlined />}
                loading={running}
                disabled={!selectedRows.length}
                onClick={runBatch}
              >
                启动后台处理 {selectedIds.length} 只小鼠 · {selectedRows.length} 条记录
              </Button>
              {activeBatchId && (
                <Button danger onClick={cancelBatch}>
                  终止本批任务
                </Button>
              )}
              {!activeBatchId && latestBatch?.jobs.some(job => job.status === 'failed') && (
                <Button onClick={retryFailed}>重试失败任务</Button>
              )}
            </Space>
          )}
        >
          <Alert
            type="info"
            showIcon
            message="默认自动勾选所有输入完整、标定完整且没有正式结果的记录"
            description="任务由后台持久化队列顺序执行；离开页面不会终止，同一记录不会重复提交。未来并行 Worker 仍使用同一入口。"
            style={{ marginBottom: 14 }}
          />
          <Table
            rowKey="mouse_db_id"
            loading={loading}
            dataSource={subjects}
            pagination={{ pageSize: 15 }}
            rowSelection={{
              selectedRowKeys: selectedIds,
              preserveSelectedRowKeys: true,
              getCheckboxProps: (item: BatchSubject) => ({ disabled: item.configurableRecords.length === 0 }),
              // Ant Design's built-in header action only receives the current
              // page. This checkbox intentionally owns the whole result set.
              columnTitle: (
                <Checkbox
                  aria-label="跨页全选可运行小鼠"
                  title="选择全部可运行小鼠（跨分页）"
                  checked={allSelectableSubjectsSelected}
                  indeterminate={!allSelectableSubjectsSelected && someSelectableSubjectsSelected}
                  onChange={event => setSelectedIds(event.target.checked ? selectableSubjectIds : [])}
                />
              ),
              onSelect: (item: BatchSubject, selected: boolean) => setSelectedIds(current => (
                selected
                  ? Array.from(new Set([...current, item.mouse_db_id]))
                  : current.filter(id => id !== item.mouse_db_id)
              )),
            }}
          >
            <Table.Column title="小鼠" dataIndex="mouse_id" />
            <Table.Column
              title="完整实验记录"
              render={(_: unknown, item: BatchSubject) => (
                <Space direction="vertical" size={0}>
                  {item.records.map(record => (
                    <Text key={record.id} type="secondary">
                      第 {record.repeat_number} 次 · {record.performed_at?.slice(0, 10) || '未填写日期'} · {STATUS_META[record.preflight].label}
                    </Text>
                  ))}
                </Space>
              )}
            />
            <Table.Column
              title="预检/运行状态"
              width={260}
              render={(_: unknown, item: BatchSubject) => (
                <Space direction="vertical" size={2} style={{ width: '100%' }}>
                  <Tag color={item.readyRecords.length ? 'green' : 'default'}>
                    {item.readyRecords.length ? `${item.readyRecords.length} 条可运行` : '当前无需运行'}
                  </Tag>
                  {item.records.some(record => record.preflight === 'running') && (
                    <Progress
                      percent={Math.max(
                        ...item.records.map(record => record.progress || 0),
                      )}
                      size="small"
                      status="active"
                    />
                  )}
                </Space>
              )}
            />
            <Table.Column
              title="操作"
              width={130}
              render={(_: unknown, item: BatchSubject) => (
                <Button
                  type="link"
                  icon={<ExperimentOutlined />}
                  onClick={() => navigate(
                    `/workspace/${item.records[0].experiment_id}?record_id=${item.records[0].id}`,
                  )}
                >
                  查看记录
                </Button>
              )}
            />
          </Table>
        </Card>
      )}
    </div>
  )
}
