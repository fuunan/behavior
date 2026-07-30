import { useEffect, useMemo, useRef, useState } from 'react'
import {
  Alert, Button, Card, Col, Empty, Input, InputNumber, Row, Select, Space,
  Steps, Switch, Table, Tag, Typography, message, Modal, DatePicker, Progress,
  Drawer, Popconfirm,
} from 'antd'
import type { ChangeEvent, ComponentType, Key } from 'react'
import {
  ApartmentOutlined, CheckCircleOutlined, FolderOpenOutlined,
  DeleteOutlined, EditOutlined, LinkOutlined, PlayCircleOutlined,
  SyncOutlined,
} from '@ant-design/icons'
import dayjs from 'dayjs'
import { listProjects, type Project } from '../api/projects'
import { listProjectExperimentRecords } from '../api/experiments'
import {
  createMouseExperiment, listMice, type Mouse, type MouseExperimentRecord,
} from '../api/mice'
import {
  assignPreprocessOutput, createPreprocessRecipe, deletePreprocessAssignment,
  createRawAcquisition, deleteRawRecording,
  executePreprocessingBatch, getPreprocessBatchProgress, listPreprocessAssignments,
  getAcquisitionAssignmentDrafts, getRawLibraryInfo, getRawRecordingLineage,
  listPreprocessOutputs, listRecordings, syncRawLibrary, updateRawRecording,
  uploadRecordingFolder, confirmAcquisitionAssignmentDrafts,
  validateTimeSegments,
  type AssetAssignment, type PreprocessBatchProgress,
  type PreprocessOutput, type RawRecording, type RawRecordingLineage,
} from '../api/preprocessing'
import {
  listParadigms, type ParadigmDefinition,
} from '../api/workflows'
import MaskEditor, {
  type ActivityMask,
} from '../components/MaskEditor'
import PreprocessTimeline from '../components/PreprocessTimeline'

const GridCol = Col as ComponentType<any>

const defaultCircleMask = (): ActivityMask => ({
  shape: 'circle',
  coordinate_space: 'normalized',
  center: { x: 0.5, y: 0.5 },
  radius: 0.4,
  margin_px: 0,
})

const defaultEllipseMask = (): ActivityMask => ({
  shape: 'ellipse',
  coordinate_space: 'normalized',
  center: { x: 0.5, y: 0.5 },
  radius_x: 0.4,
  radius_y: 0.34,
  margin_px: 0,
})

const defaultEpmMask = (): ActivityMask => ({
  shape: 'polygon',
  coordinate_space: 'normalized',
  points: [
    { x: 0.42, y: 0.05 }, { x: 0.58, y: 0.05 },
    { x: 0.58, y: 0.42 }, { x: 0.95, y: 0.42 },
    { x: 0.95, y: 0.58 }, { x: 0.58, y: 0.58 },
    { x: 0.58, y: 0.95 }, { x: 0.42, y: 0.95 },
    { x: 0.42, y: 0.58 }, { x: 0.05, y: 0.58 },
    { x: 0.05, y: 0.42 }, { x: 0.42, y: 0.42 },
  ],
  margin_px: 0,
})

export default function PreprocessingPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState<number>()
  const [recordings, setRecordings] = useState<RawRecording[]>([])
  const [selectedRecording, setSelectedRecording] = useState<number>()
  const [selectedRecordingIds, setSelectedRecordingIds] = useState<number[]>([])
  const [outputs, setOutputs] = useState<PreprocessOutput[]>([])
  const [rows, setRows] = useState(2)
  const [cols, setCols] = useState(2)
  const [materialize, setMaterialize] = useState(true)
  const [operationType, setOperationType] = useState<'grid_split' | 'activity_mask'>('grid_split')
  const [activityMask, setActivityMask] = useState<ActivityMask>(defaultEllipseMask)
  const [experimentRecords, setExperimentRecords] =
    useState<MouseExperimentRecord[]>([])
  const [projectMice, setProjectMice] = useState<Mouse[]>([])
  const [mouseMap, setMouseMap] = useState<Record<number, number>>({})
  const [recordMap, setRecordMap] = useState<Record<number, number>>({})
  const [slotMap, setSlotMap] = useState<Record<number, string>>({})
  const [sessionMap, setSessionMap] = useState<Record<number, number>>({})
  const [trialMap, setTrialMap] = useState<Record<number, number>>({})
  const [assignments, setAssignments] = useState<Record<number, AssetAssignment>>({})
  const [paradigms, setParadigms] = useState<ParadigmDefinition[]>([])
  const [timeSegmentsText, setTimeSegmentsText] = useState('')
  const [uploadProgress, setUploadProgress] = useState(0)
  const [processing, setProcessing] = useState(false)
  const [preprocessProgress, setPreprocessProgress] =
    useState<PreprocessBatchProgress>()
  const folderInputRef = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [createExperimentOpen, setCreateExperimentOpen] = useState(false)
  const [creatingForOutput, setCreatingForOutput] = useState<number>()
  const [newExperimentName, setNewExperimentName] = useState('')
  const [newExperimentParadigm, setNewExperimentParadigm] = useState('OF')
  const [newExperimentMouse, setNewExperimentMouse] = useState<number>()
  const [newExperimentAt, setNewExperimentAt] = useState(dayjs())
  const [rawLibraryRoot, setRawLibraryRoot] = useState('')
  const [syncingLibrary, setSyncingLibrary] = useState(false)
  const [editingRecording, setEditingRecording] = useState<RawRecording>()
  const [editDisplayName, setEditDisplayName] = useState('')
  const [editNotes, setEditNotes] = useState('')
  const [editTags, setEditTags] = useState('')
  const [lineage, setLineage] = useState<RawRecordingLineage>()
  const [lineageRecording, setLineageRecording] = useState<RawRecording>()
  const [acquisitionOpen, setAcquisitionOpen] = useState(false)
  const [acquisitionName, setAcquisitionName] = useState('')

  useEffect(() => {
    Promise.all([
      listProjects(),
      listParadigms(),
      listRecordings(),
      listPreprocessOutputs(),
      getRawLibraryInfo(),
    ])
      .then(([projectItems, definitions, recordingItems, outputItems, rawInfo]) => {
        setProjects(projectItems)
        setParadigms(definitions)
        setRecordings(recordingItems)
        setOutputs(outputItems)
        setSelectedRecording(recordingItems[0]?.id)
        setRawLibraryRoot(rawInfo.root)
      })
      .catch(() => message.error('加载视频预处理工作台失败'))
  }, [])

  useEffect(() => {
    if (!projectId) {
      setExperimentRecords([])
      setProjectMice([])
      return
    }
    Promise.all([
      listProjectExperimentRecords(projectId),
      listMice(projectId),
      listPreprocessAssignments(),
    ]).then(([recordItems, mouseItems, assignmentItems]) => {
      setExperimentRecords(recordItems)
      setProjectMice(mouseItems)
      setAssignments(Object.fromEntries(
        assignmentItems.map(item => [item.output_id, item]),
      ))
    }).catch(() => message.error('加载目标项目失败'))
  }, [projectId])

  const createAssignmentExperiment = async () => {
    if (
      !projectId
      || !newExperimentName.trim()
      || !newExperimentMouse
      || !creatingForOutput
    ) {
      message.warning('请填写实验名称并选择一只小鼠')
      return
    }
    try {
      const record = await createMouseExperiment(newExperimentMouse, {
        name: newExperimentName,
        paradigm: newExperimentParadigm,
        performed_at: newExperimentAt.toISOString(),
      })
      setExperimentRecords(current => [record, ...current])
      setRecordMap(current => ({
        ...current,
        [creatingForOutput]: record.id,
      }))
      setCreateExperimentOpen(false)
      setCreatingForOutput(undefined)
      setNewExperimentName('')
      setNewExperimentMouse(undefined)
      message.success('实验记录已创建，可以继续完成视频分配')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '创建逐鼠实验记录失败')
    }
  }

  const chooseRecordingFolder = () => {
    folderInputRef.current?.click()
  }

  const uploadSelectedFolder = async (event: ChangeEvent<HTMLInputElement>) => {
    const allFiles = Array.from(event.target.files || [])
    const allowed = new Set(['.avi', '.mp4', '.mov', '.mkv', '.wmv', '.m4v'])
    const videoFiles = allFiles.filter(file => {
      const suffix = file.name.slice(file.name.lastIndexOf('.')).toLowerCase()
      return allowed.has(suffix)
    })
    if (videoFiles.length === 0) {
      message.warning('所选文件夹及其子文件夹中没有支持的视频')
      event.target.value = ''
      return
    }
    setBusy(true)
    setUploadProgress(0)
    try {
      const items = await uploadRecordingFolder(
        undefined,
        videoFiles,
        setUploadProgress,
      )
      setRecordings(current => {
        const merged = new Map(current.map(item => [item.id, item]))
        items.forEach(item => merged.set(item.id, item))
        return [...merged.values()]
      })
      setSelectedRecording(items[0]?.id)
      setSelectedRecordingIds(items.map(item => item.id))
      const ignored = allFiles.length - videoFiles.length
      message.success(
        `已导入 ${items.length} 份视频${ignored ? `，忽略 ${ignored} 个非视频文件` : ''}`,
      )
    } catch (error: any) {
      message.error(
        error?.response?.status === 405
          ? '当前本机服务版本过旧，请从系统托盘退出 BehaviorApp 后重新运行 run.bat'
          : error?.response?.data?.detail || '文件夹视频导入失败',
      )
    } finally {
      setBusy(false)
      setUploadProgress(0)
      event.target.value = ''
    }
  }

  const syncExistingRawLibrary = async () => {
    setSyncingLibrary(true)
    try {
      const imported = await syncRawLibrary()
      const all = await listRecordings()
      setRecordings(all)
      if (!selectedRecording && all[0]) setSelectedRecording(all[0].id)
      message.success(
        imported.length
          ? `已登记 ${imported.length} 份项目内原始录像`
          : 'Raw 素材区已同步，没有发现未登记视频',
      )
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '同步 Raw 素材区失败')
    } finally {
      setSyncingLibrary(false)
    }
  }

  const openRecordingEditor = (recording: RawRecording) => {
    setEditingRecording(recording)
    setEditDisplayName(recording.display_name || recording.filename)
    setEditNotes(recording.notes || '')
    setEditTags((recording.tags || []).join(', '))
  }

  const saveRecordingMetadata = async () => {
    if (!editingRecording) return
    try {
      const updated = await updateRawRecording(editingRecording.id, {
        display_name: editDisplayName.trim() || editingRecording.filename,
        notes: editNotes,
        tags: editTags.split(/[,，]/).map(item => item.trim()).filter(Boolean),
      })
      setRecordings(current => current.map(
        item => item.id === updated.id ? updated : item,
      ))
      setEditingRecording(undefined)
      message.success('Raw 素材档案已更新')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '更新 Raw 素材失败')
    }
  }

  const showRecordingLineage = async (recording: RawRecording) => {
    try {
      setLineageRecording(recording)
      setLineage(await getRawRecordingLineage(recording.id))
    } catch (error: any) {
      setLineageRecording(undefined)
      message.error(error?.response?.data?.detail || '读取素材去向失败')
    }
  }

  const removeRecording = async (recording: RawRecording) => {
    try {
      await deleteRawRecording(recording.id)
      setRecordings(current => current.filter(item => item.id !== recording.id))
      setSelectedRecordingIds(current => current.filter(id => id !== recording.id))
      if (selectedRecording === recording.id) setSelectedRecording(undefined)
      message.success('未引用原片已移入 raw/trash，可从备份中恢复')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '删除 Raw 素材失败')
    }
  }

  const saveAcquisitionAndAssign = async () => {
    if (!projectId || !acquisitionName.trim()) {
      message.warning('请选择项目并填写采集记录名称')
      return
    }
    const prepared = outputs.flatMap(output => {
      if (assignments[output.id]) return []
      const record = experimentRecords.find(
        candidate => candidate.id === recordMap[output.id],
      )
      const mouseId = mouseMap[output.id]
      if (!record || !mouseId) return []
      const slots = paradigms.find(
        definition => definition.code === record.paradigm,
      )?.input_contract?.slots || []
      const slotKey = slotMap[output.id] || slots[0]?.key
      if (!slotKey) return []
      const identity = output.transformation?.identity || {}
      return [{
        output,
        record,
        rule: {
          match: {
            recording_id: output.recording_id,
            time_code: identity.time_code || 'TALL',
            spatial_code: identity.spatial_code || 'FULL',
          },
          target: {
            experiment_id: record.experiment_id,
            mouse_id: mouseId,
            slot_key: slotKey,
            session_number: sessionMap[output.id],
            trial_number: trialMap[output.id],
            role: 'focal',
          },
        },
      }]
    })
    if (!prepared.length) {
      message.warning('请先在表格中为至少一个子单元选择小鼠、实验和槽位')
      return
    }
    setBusy(true)
    try {
      const paradigmsUsed = new Set(prepared.map(item => item.record.paradigm))
      const acquisition = await createRawAcquisition({
        project_id: projectId,
        name: acquisitionName.trim(),
        paradigm: paradigmsUsed.size === 1 ? prepared[0].record.paradigm : '',
        acquired_at: prepared[0].record.performed_at || undefined,
        recording_ids: [...new Set(prepared.map(item => item.output.recording_id))],
        assignment_rules: prepared.map(item => item.rule),
        notes: '由视频预处理分配矩阵建立；规则来自用户确认的小鼠、实验槽位与技术子单元。',
      })
      const drafts = await getAcquisitionAssignmentDrafts(acquisition.id)
      const readyIds = drafts
        .filter(item => item.status === 'ready')
        .map(item => Number(item.output_id))
      const created = await confirmAcquisitionAssignmentDrafts(
        acquisition.id, readyIds,
      )
      setAssignments(current => ({
        ...current,
        ...Object.fromEntries(created.map(item => [item.output_id, item])),
      }))
      setAcquisitionOpen(false)
      setAcquisitionName('')
      message.success(`采集记录已保存，并确认 ${created.length} 条自动分配`)
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '保存采集记录并批量分配失败')
    } finally {
      setBusy(false)
    }
  }

  const runPreprocessing = async () => {
    if (selectedRecordingIds.length === 0) {
      message.warning('请先登记并选择至少一份原始录像')
      return
    }
    if (
      operationType === 'activity_mask'
      && activityMask.shape === 'polygon'
      && activityMask.points.length < 3
    ) {
      message.warning('多边形活动区域至少需要绘制 3 个点')
      return
    }
    setBusy(true)
    setProcessing(true)
    const jobId = (
      globalThis.crypto?.randomUUID?.()
      || `preprocess-${Date.now()}-${Math.random().toString(16).slice(2)}`
    )
    setPreprocessProgress({
      job_id: jobId,
      status: 'running',
      percent: 0,
      completed_recordings: 0,
      total_recordings: selectedRecordingIds.length,
      current_relative_path: '',
      error: '',
    })
    let progressTimer: ReturnType<typeof setInterval> | undefined
    try {
      const timeSegments = timeSegmentsText
        .split(/\r?\n/)
        .map(line => line.trim())
        .filter(Boolean)
        .map((line, index) => {
          const [label, start, end] = line.split(',').map(value => value.trim())
          const startSec = Number(start)
          const endSec = Number(end)
          if (!label || !Number.isFinite(startSec) || !Number.isFinite(endSec) || endSec <= startSec) {
            throw new Error(`第 ${index + 1} 个时间段应为“标签,开始秒,结束秒”`)
          }
          return { label, start_sec: startSec, end_sec: endSec }
        })
      if (timeSegments.length) {
        const selectedDurations = recordings
          .filter(item => selectedRecordingIds.includes(item.id))
          .map(item => Number(item.media_info.duration_sec || 0))
          .filter(value => value > 0)
        if (selectedDurations.length) {
          const shortestDuration = Math.min(...selectedDurations)
          const validation = await validateTimeSegments(shortestDuration, timeSegments)
          if (!validation.valid) {
            throw new Error(validation.errors.map(item => item.message).join('；'))
          }
        }
      }
      const operation = operationType === 'grid_split'
        ? {
          type: 'grid_split',
          rows,
          cols,
          start_sec: 0,
          rotate: 0,
          time_segments: timeSegments,
        }
        : {
          type: 'activity_mask',
          mask: activityMask,
          start_sec: 0,
          rotate: 0,
          time_segments: timeSegments,
        }
      const recipe = await createPreprocessRecipe({
        name: operationType === 'grid_split'
          ? `${rows}×${cols} 网格${materialize ? '实体' : '虚拟'}切割`
          : `${
            activityMask.shape === 'ellipse'
              ? 'Barnes 椭圆形'
              : activityMask.shape === 'circle'
                ? '圆形'
                : 'EPM 多边形'
          }活动区域掩膜`,
        materialize,
        operations: [operation],
      })
      const refreshProgress = async () => {
        try {
          setPreprocessProgress(await getPreprocessBatchProgress(jobId))
        } catch {
          // The POST may reach the server just after the first progress poll.
        }
      }
      progressTimer = setInterval(refreshProgress, 600)
      const result = await executePreprocessingBatch(
        selectedRecordingIds,
        recipe.id,
        jobId,
      )
      await refreshProgress()
      setOutputs(result.outputs)
      setAssignments({})
      setMouseMap({})
      setRecordMap({})
      setSlotMap({})
      message.success(
        operationType === 'activity_mask'
          ? '活动区域掩膜已生成并绑定到视频产物'
          : `预处理完成，生成 ${result.outputs.length} 个标准视频产物`,
      )
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '预处理失败')
    } finally {
      if (progressTimer) clearInterval(progressTimer)
      setBusy(false)
      setProcessing(false)
    }
  }

  const assignOutput = async (output: PreprocessOutput) => {
    const record = experimentRecords.find(
      item => item.id === recordMap[output.id],
    )
    if (!record) {
      message.warning('请选择目标小鼠实验记录')
      return
    }
    try {
      const definition = paradigms.find(item => item.code === record.paradigm)
      const slots = definition?.input_contract?.slots || []
      const slotKey = slotMap[output.id] || slots[0]?.key
      if (!slotKey) {
        message.warning('当前实验没有可分配的输入槽位')
        return
      }
      const assignment = await assignPreprocessOutput({
        output_id: output.id,
        experiment_id: record.experiment_id,
        mouse_id: record.mouse_db_id,
        role: 'focal',
        slot_key: slotKey,
        session_number: sessionMap[output.id],
        trial_number: trialMap[output.id],
      })
      setAssignments(current => ({ ...current, [output.id]: assignment }))
      message.success(`${output.name} 已分配`)
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '分配失败')
    }
  }

  const unassignOutput = async (output: PreprocessOutput) => {
    const assignment = assignments[output.id]
    if (!assignment) return
    try {
      await deletePreprocessAssignment(assignment.id)
      setAssignments(current => {
        const next = { ...current }
        delete next[output.id]
        return next
      })
      message.success(`${output.name} 的分配已撤销`)
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '撤销分配失败')
    }
  }

  const currentRecording = useMemo(
    () => recordings.find(item => item.id === selectedRecording),
    [recordings, selectedRecording],
  )

  return (
    <div className="preprocessing-workspace">
      <Typography.Title level={4}>视频预处理</Typography.Title>
      <Typography.Paragraph type="secondary">
        在此登记原始录像，并通过空间切分、时间切段或活动区域掩膜生成可追溯的视频子单元。
        处理完成后，可将每个子单元分配到指定小鼠的实验记录和输入阶段。
      </Typography.Paragraph>
      <Steps
        current={outputs.length ? 2 : recordings.length ? 1 : 0}
        items={[
          { title: '登记原始录像', icon: <FolderOpenOutlined /> },
          { title: '预处理与质控', icon: <ApartmentOutlined /> },
          { title: '分配到项目与小鼠', icon: <LinkOutlined /> },
        ]}
        style={{ marginBottom: 20 }}
      />

      <Row gutter={16}>
        <GridCol xs={24} xl={9}>
          <Card title="1. Raw 素材库">
            <input
              ref={folderInputRef}
              type="file"
              aria-label="视频文件夹选择器"
              accept=".avi,.mp4,.mov,.mkv,.wmv,.m4v,video/*"
              multiple
              hidden
              onChange={uploadSelectedFolder}
              {...({ webkitdirectory: '', directory: '' } as any)}
            />
            <Space wrap style={{ marginTop: 12 }}>
              <Button
                type="primary"
                icon={<FolderOpenOutlined />}
                loading={busy}
                onClick={chooseRecordingFolder}
              >
                上传并复制到 Raw 素材库
              </Button>
              <Button
                icon={<SyncOutlined />}
                loading={syncingLibrary}
                onClick={syncExistingRawLibrary}
              >
                同步项目内已有 Raw
              </Button>
            </Space>
            <Typography.Paragraph type="secondary" style={{ marginTop: 8 }}>
              上传会将原片复制到项目内的只读素材区，并保留原相对路径、校验值和采集档案。
              项目整体移动后仍可通过相对存储键定位，不再依赖外部文件路径。
            </Typography.Paragraph>
            {rawLibraryRoot && (
              <Typography.Paragraph
                copyable={{ text: rawLibraryRoot }}
                type="secondary"
                ellipsis={{ rows: 1, tooltip: rawLibraryRoot }}
              >
                存储位置：{rawLibraryRoot}
              </Typography.Paragraph>
            )}
            {busy && uploadProgress > 0 && (
              <Progress percent={uploadProgress} size="small" status="active" />
            )}
            {recordings.length > 0 && (
              <>
                <Space style={{ width: '100%', justifyContent: 'space-between' }}>
                  <label>视频清单（勾选一项或多项处理）</label>
                  <Space size={4}>
                    <Button
                      type="link"
                      size="small"
                      onClick={() => setSelectedRecordingIds(recordings.map(item => item.id))}
                    >
                      全选
                    </Button>
                    <Button type="link" size="small" onClick={() => setSelectedRecordingIds([])}>
                      清空
                    </Button>
                  </Space>
                </Space>
                <Table
                  size="small"
                  rowKey="id"
                  pagination={{ pageSize: 8, size: 'small' }}
                  dataSource={recordings}
                  rowSelection={{
                    selectedRowKeys: selectedRecordingIds,
                    onChange: (keys: Key[]) => {
                      const ids = keys.map(Number)
                      setSelectedRecordingIds(ids)
                      if (!ids.includes(selectedRecording || -1)) {
                        setSelectedRecording(ids[0])
                      }
                    },
                  }}
                  onRow={(item: RawRecording) => ({
                    onClick: () => setSelectedRecording(item.id),
                    style: {
                      cursor: 'pointer',
                      background: item.id === selectedRecording ? '#f0f8f7' : undefined,
                    },
                  })}
                >
                  <Table.Column
                    title="素材"
                    dataIndex="relative_path"
                    ellipsis
                    render={(value: string, item: RawRecording) => (
                      <Space direction="vertical" size={0}>
                        <Typography.Text strong title={item.display_name || item.filename}>
                          {item.display_name || item.filename}
                        </Typography.Text>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          {value || item.filename}
                        </Typography.Text>
                        <Space size={3} wrap>
                          {(item.tags || []).slice(0, 3).map(tag => <Tag key={tag}>{tag}</Tag>)}
                        </Space>
                      </Space>
                    )}
                  />
                  <Table.Column
                    title="画面"
                    width={82}
                    render={(_: unknown, item: RawRecording) =>
                      `${item.media_info.width}×${item.media_info.height}`
                    }
                  />
                  <Table.Column
                    title="管理"
                    width={118}
                    render={(_: unknown, item: RawRecording) => (
                      <Space size={2}>
                        <Button
                          aria-label={`${item.filename} 编辑素材档案`}
                          size="small"
                          icon={<EditOutlined />}
                          onClick={event => {
                            event.stopPropagation()
                            openRecordingEditor(item)
                          }}
                        />
                        <Button
                          aria-label={`${item.filename} 查看实验去向`}
                          size="small"
                          icon={<ApartmentOutlined />}
                          onClick={event => {
                            event.stopPropagation()
                            showRecordingLineage(item)
                          }}
                        />
                        <Popconfirm
                          title="删除这份未引用的 Raw 素材？"
                          description="有预处理产物或实验引用时系统会拒绝删除。"
                          onConfirm={() => removeRecording(item)}
                        >
                          <Button
                            aria-label={`${item.filename} 删除素材`}
                            size="small"
                            danger
                            icon={<DeleteOutlined />}
                            onClick={event => event.stopPropagation()}
                          />
                        </Popconfirm>
                      </Space>
                    )}
                  />
                </Table>
              </>
            )}
            {currentRecording && (
              <Alert
                style={{ marginTop: 14 }}
                type="success"
                showIcon
                message={`${currentRecording.media_info.width}×${currentRecording.media_info.height} · ${currentRecording.media_info.fps} FPS`}
                description={`时长 ${currentRecording.media_info.duration_sec.toFixed(2)} 秒；原片保持只读，编辑仅修改档案信息`}
              />
            )}
          </Card>

          <Card title="2. 预处理配方" style={{ marginTop: 16 }}>
            <label>处理类型</label>
            <Select
              aria-label="处理类型"
              value={operationType}
              onChange={value => {
                setOperationType(value)
                if (value === 'activity_mask') setMaterialize(false)
              }}
              options={[
                { value: 'grid_split', label: '多鼠视频网格分割' },
                { value: 'activity_mask', label: '单视频活动区域掩膜' },
              ]}
            />
            {operationType === 'grid_split' ? (
              <>
                <Space style={{ marginTop: 16 }}>
                  <span>网格</span>
                  <InputNumber min={1} max={12} value={rows} onChange={value => setRows(value || 1)} />
                  <span>行 ×</span>
                  <InputNumber min={1} max={12} value={cols} onChange={value => setCols(value || 1)} />
                  <span>列</span>
                </Space>
              </>
            ) : (
              <div style={{ marginTop: 16 }}>
                <label>掩膜形状</label>
                <Select
                  aria-label="掩膜形状"
                  value={activityMask.shape}
                  onChange={shape => setActivityMask(
                    shape === 'ellipse'
                      ? defaultEllipseMask()
                      : shape === 'circle'
                        ? defaultCircleMask()
                        : defaultEpmMask(),
                  )}
                  options={[
                    { value: 'ellipse', label: '椭圆区域（Barnes）' },
                    { value: 'circle', label: '圆形区域（其他圆形装置）' },
                    { value: 'polygon', label: '多边形区域（十字高架/自定义）' },
                  ]}
                />
                {currentRecording ? (
                  <MaskEditor
                    recordingId={currentRecording.id}
                    width={currentRecording.media_info.width}
                    height={currentRecording.media_info.height}
                    value={activityMask}
                    onChange={setActivityMask}
                  />
                ) : (
                  <Alert
                    type="info"
                    message="登记并选择录像后即可在首帧上绘制活动区域"
                    style={{ marginTop: 12 }}
                  />
                )}
                <Space style={{ marginTop: 12 }}>
                  <span>边缘余量</span>
                  <InputNumber
                    min={-100}
                    max={100}
                    addonAfter="px"
                    value={activityMask.margin_px}
                    onChange={value => setActivityMask({
                      ...activityMask,
                      margin_px: value || 0,
                    })}
                  />
                </Space>
                <Typography.Paragraph type="secondary" style={{ marginTop: 6 }}>
                  正值向外扩展，负值向内收缩。掩膜会作为独立 PNG 保存，并在背景建模和逐帧追踪时自动应用。
                </Typography.Paragraph>
              </div>
            )}
            <label>时间切段（可选，每行：标签,开始秒,结束秒）</label>
            <Input.TextArea
              aria-label="时间切段"
              rows={3}
              value={timeSegmentsText}
              onChange={(event: ChangeEvent<HTMLTextAreaElement>) =>
                setTimeSegmentsText(event.target.value)
              }
              placeholder={'phase1,0,600\nphase2,600,1200\nphase3,1200,1800'}
            />
            {currentRecording && (
              <PreprocessTimeline
                recording={currentRecording}
                value={timeSegmentsText}
                onChange={setTimeSegmentsText}
              />
            )}
            <Typography.Paragraph type="secondary" style={{ marginTop: 6 }}>
              时间轴中的切点只是技术时间范围；空间切割与时间切段会组合执行。例如 3 份四格录像生成 12 个子单元；
              1 份四格录像配 3 个时间段也生成 12 个子单元。正式阶段语义仍在分配时确认。
            </Typography.Paragraph>
            <div style={{ marginTop: 16 }}>
              <Space>
                <Switch checked={materialize} onChange={setMaterialize} />
                <span>生成独立视频文件</span>
              </Space>
              <Typography.Paragraph type="secondary" style={{ marginTop: 6 }}>
                {operationType === 'activity_mask'
                  ? '关闭时保留原视频并单独保存掩膜；开启时还会生成区域外置黑的独立视频。两种方式追踪时都会使用掩膜。'
                  : '关闭时保存虚拟 ROI，节省空间；正式追踪前建议生成独立文件。'}
              </Typography.Paragraph>
            </div>
            <Button
              type="primary"
              icon={<PlayCircleOutlined />}
              loading={busy}
              disabled={
                selectedRecordingIds.length === 0
                || (
                  operationType === 'activity_mask'
                  && activityMask.shape === 'polygon'
                  && activityMask.points.length < 3
                )
              }
              onClick={runPreprocessing}
            >
              执行预处理
            </Button>
            {processing && (
              <Alert
                type="info"
                showIcon
                style={{ marginTop: 12 }}
                message={`正在处理 ${selectedRecordingIds.length} 份视频，请勿关闭应用`}
                description={
                  <Space direction="vertical" style={{ width: '100%' }}>
                    <Progress
                      percent={Math.round(preprocessProgress?.percent || 0)}
                      status="active"
                    />
                    <Typography.Text type="secondary">
                      {preprocessProgress?.current_relative_path
                        ? `当前：${preprocessProgress.current_relative_path}；`
                        : ''}
                      已完成 {preprocessProgress?.completed_recordings || 0}/
                      {preprocessProgress?.total_recordings || selectedRecordingIds.length} 份视频。
                      {materialize
                        ? '正在逐帧生成独立视频。'
                        : '正在生成虚拟子单元和掩膜。'}
                    </Typography.Text>
                  </Space>
                }
              />
            )}
          </Card>
        </GridCol>

        <GridCol xs={24} xl={15}>
          <Card title="3. 标准产物与小鼠分配">
            {outputs.length === 0 ? (
              <Empty description="完成预处理后在此分配产物" />
            ) : (
              <>
                <Space wrap style={{ marginBottom: 16 }}>
                  <Typography.Text strong>目标项目</Typography.Text>
                  <Select
                    aria-label="目标项目"
                    style={{ width: 240 }}
                    value={projectId}
                    placeholder="在分配时选择项目"
                    onChange={setProjectId}
                    options={projects.map(item => ({ value: item.id, label: item.name }))}
                  />
                  <Button
                    icon={<ApartmentOutlined />}
                    disabled={!projectId}
                    onClick={() => {
                      setAcquisitionName(`采集记录_${dayjs().format('YYYYMMDD_HHmm')}`)
                      setAcquisitionOpen(true)
                    }}
                  >
                    保存采集记录并批量分配
                  </Button>
                </Space>
                {!projectId && (
                  <Alert
                    type="info"
                    showIcon
                    message="标准子单元已经备好；请选择目标项目，再为每个子单元选择逐鼠实验记录和输入槽位。"
                    style={{ marginBottom: 16 }}
                  />
                )}
                {projectId && experimentRecords.length === 0 && (
                  <Alert
                    type="info"
                    showIcon
                    message="该项目尚无实验记录。选择目标小鼠后，可在当前分配表中直接创建。"
                    style={{ marginBottom: 16 }}
                  />
                )}
                <Table
                  dataSource={outputs}
                  rowKey="id"
                  pagination={{ pageSize: 20, showSizeChanger: true }}
                  scroll={{ x: 1720 }}
                >
                  <Table.Column
                    title="预览"
                    width={100}
                    render={(_: unknown, item: PreprocessOutput) => (
                      <img
                        src={`/api/v1/preprocessing/outputs/${item.id}/preview-frame`}
                        alt={`子单元 ${item.id} 画面预览`}
                        style={{ width: 84, height: 64, objectFit: 'cover', borderRadius: 4 }}
                      />
                    )}
                  />
                  <Table.Column
                    title="来源与子单元"
                    width={330}
                    render={(_: unknown, item: PreprocessOutput) => {
                      const identity = item.transformation?.identity || {}
                      return (
                        <Space direction="vertical" size={3}>
                          <Typography.Text
                            strong
                            title={identity.source_relative_path || item.name}
                          >
                            {identity.source_relative_path || item.name}
                          </Typography.Text>
                          <Space size={4} wrap>
                            <Tag color="geekblue">
                              {identity.time_display || 'TALL 全时段'}
                            </Tag>
                            <Tag color="purple">
                              {identity.spatial_display || item.transformation?.label}
                            </Tag>
                          </Space>
                          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                            {item.name}
                          </Typography.Text>
                        </Space>
                      )
                    }}
                  />
                  <Table.Column
                    title="尺寸"
                    width={110}
                    render={(_: unknown, item: PreprocessOutput) =>
                      `${item.media_info.width}×${item.media_info.height}`
                    }
                  />
                  <Table.Column
                    title="类型"
                    width={90}
                    render={(_: unknown, item: PreprocessOutput) => (
                      <Space size={4}>
                        <Tag color={item.is_virtual ? 'gold' : 'green'}>
                          {item.is_virtual ? '虚拟' : '独立文件'}
                        </Tag>
                        {item.mask_path && <Tag color="cyan">活动掩膜</Tag>}
                      </Space>
                    )}
                  />
                  <Table.Column
                    title="目标小鼠"
                    width={220}
                    render={(_: unknown, item: PreprocessOutput) => {
                      const assignment = assignments[item.id]
                      return (
                        <Select
                          aria-label={`${item.name} 目标小鼠`}
                          style={{ width: 200 }}
                          value={mouseMap[item.id] || assignment?.mouse_id}
                          disabled={Boolean(assignment) || !projectId}
                          placeholder="选择目标小鼠"
                          showSearch
                          optionFilterProp="label"
                          onChange={value => {
                            setMouseMap(current => ({ ...current, [item.id]: value }))
                            setRecordMap(current => {
                              const next = { ...current }
                              delete next[item.id]
                              return next
                            })
                            setSlotMap(current => {
                              const next = { ...current }
                              delete next[item.id]
                              return next
                            })
                          }}
                          options={projectMice.map(mouse => ({
                            value: mouse.id,
                            label: `${mouse.mouse_id} · ${mouse.genotype || '未标注'}`,
                          }))}
                        />
                      )
                    }}
                  />
                  <Table.Column
                    title="所属实验"
                    width={350}
                    render={(_: unknown, item: PreprocessOutput) => {
                      const assignment = assignments[item.id]
                      const mouseId = mouseMap[item.id] || assignment?.mouse_id
                      const assignedRecord = assignment
                        ? experimentRecords.find(record =>
                          record.experiment_id === assignment.experiment_id
                          && record.mouse_db_id === assignment.mouse_id)
                        : undefined
                      const records = experimentRecords.filter(
                        record => record.mouse_db_id === mouseId,
                      )
                      return (
                        <Select
                          aria-label={`${item.name} 所属实验`}
                          style={{ width: 330 }}
                          value={recordMap[item.id] || assignedRecord?.id}
                          disabled={Boolean(assignment) || !mouseId}
                          placeholder={mouseId ? '选择已有记录或新建' : '请先选择小鼠'}
                          showSearch
                          optionFilterProp="label"
                          onChange={value => {
                            if (String(value) === '__create__') {
                              const mouse = projectMice.find(candidate => candidate.id === mouseId)
                              setCreatingForOutput(item.id)
                              setNewExperimentMouse(mouseId)
                              setNewExperimentName(
                                `${mouse?.mouse_id || 'Mouse'}_${newExperimentParadigm}_${dayjs().format('YYYYMMDD')}`,
                              )
                              setNewExperimentAt(dayjs())
                              setCreateExperimentOpen(true)
                              return
                            }
                            setRecordMap(current => ({ ...current, [item.id]: Number(value) }))
                            setSlotMap(current => {
                              const next = { ...current }
                              delete next[item.id]
                              return next
                            })
                          }}
                          options={[
                            ...records.map(record => ({
                              value: record.id,
                              label: `${record.paradigm} 第${record.repeat_number}次 · ${
                                record.performed_at?.slice(0, 16).replace('T', ' ') || '未填写时间'
                              }`,
                            })),
                            {
                              value: '__create__',
                              label: '＋ 为该小鼠新建实验记录',
                            },
                          ]}
                        />
                      )
                    }}
                  />
                  <Table.Column
                    title="实验阶段 / 输入槽位（必选）"
                    width={190}
                    render={(_: unknown, item: PreprocessOutput) => {
                      const assignment = assignments[item.id]
                      const record = experimentRecords.find(candidate =>
                        candidate.id === recordMap[item.id]
                        || (
                          assignment
                          && candidate.experiment_id === assignment.experiment_id
                          && candidate.mouse_db_id === assignment.mouse_id
                        ))
                      const slots = paradigms.find(
                        definition => definition.code === record?.paradigm,
                      )?.input_contract?.slots || []
                      if (!record) return <Tag>先选实验记录</Tag>
                      if (slots.length === 1) {
                        return <Tag color="blue">{slots[0].label}</Tag>
                      }
                      return (
                        <Select
                          aria-label={`${item.name} 实验槽位`}
                          style={{ width: 170 }}
                          value={slotMap[item.id] || assignment?.slot_key || slots[0]?.key}
                          disabled={Boolean(assignment)}
                          placeholder="选择阶段/槽位"
                          onChange={value => setSlotMap(current => ({
                            ...current,
                            [item.id]: value,
                          }))}
                          options={slots.map(slot => ({
                            value: slot.key,
                            label: `${slot.label}${slot.required ? ' *' : ''}`,
                          }))}
                        />
                      )
                    }}
                  />
                  <Table.Column
                    title="Barnes 轮次"
                    width={160}
                    render={(_: unknown, item: PreprocessOutput) => {
                      const record = experimentRecords.find(
                        candidate => candidate.id === recordMap[item.id],
                      )
                      return record?.paradigm === 'BARNES' ? (
                        <Space size={4}>
                          <InputNumber
                            aria-label={`${item.name} 训练日`}
                            min={1}
                            placeholder="日"
                            value={sessionMap[item.id]}
                            disabled={Boolean(assignments[item.id])}
                            onChange={value => setSessionMap(current => ({
                              ...current,
                              [item.id]: value || 1,
                            }))}
                          />
                          <InputNumber
                            aria-label={`${item.name} 试次`}
                            min={1}
                            placeholder="次"
                            value={trialMap[item.id]}
                            disabled={Boolean(assignments[item.id])}
                            onChange={value => setTrialMap(current => ({
                              ...current,
                              [item.id]: value || 1,
                            }))}
                          />
                        </Space>
                      ) : <Typography.Text type="secondary">—</Typography.Text>
                    }}
                  />
                  <Table.Column
                    title="操作"
                    width={150}
                    render={(_: unknown, item: PreprocessOutput) => assignments[item.id] ? (
                      <Space size={4}>
                        <Tag icon={<CheckCircleOutlined />} color="success">已分配</Tag>
                        <Button
                          size="small"
                          danger
                          onClick={() => unassignOutput(item)}
                        >
                          撤销
                        </Button>
                      </Space>
                    ) : (
                      <Button
                        size="small"
                        icon={<LinkOutlined />}
                        onClick={() => assignOutput(item)}
                      >
                        分配
                      </Button>
                    )}
                  />
                </Table>
              </>
            )}
          </Card>
        </GridCol>
      </Row>
      <Modal
        title="为目标小鼠新建实验记录"
        open={createExperimentOpen}
        onOk={createAssignmentExperiment}
        onCancel={() => {
          setCreateExperimentOpen(false)
          setCreatingForOutput(undefined)
          setNewExperimentMouse(undefined)
        }}
      >
        <Space direction="vertical" style={{ width: '100%' }}>
          <Input
            aria-label="实验名称"
            placeholder="实验名称"
            value={newExperimentName}
            onChange={event => setNewExperimentName(event.target.value)}
          />
          <Select
            aria-label="实验类型"
            value={newExperimentParadigm}
            onChange={value => {
              setNewExperimentParadigm(value)
              const mouse = projectMice.find(item => item.id === newExperimentMouse)
              setNewExperimentName(
                `${mouse?.mouse_id || 'Mouse'}_${value}_${newExperimentAt.format('YYYYMMDD')}`,
              )
            }}
            options={[
              { label: '旷场 (OF)', value: 'OF' },
              { label: '新物体识别 (NOR)', value: 'NOR' },
              { label: '十字高架 (EPM)', value: 'EPM' },
              { label: '三箱社交 (3CT)', value: '3CT' },
              { label: 'Barnes 迷宫', value: 'BARNES' },
            ]}
          />
          <DatePicker
            aria-label="实验时间"
            showTime
            value={newExperimentAt}
            onChange={value => value && setNewExperimentAt(value)}
            style={{ width: '100%' }}
          />
          <Select
            aria-label="实验小鼠"
            value={newExperimentMouse}
            disabled
            placeholder="目标小鼠"
            options={projectMice.map(mouse => ({
              value: mouse.id,
              label: `${mouse.mouse_id} · ${mouse.genotype || '未标注'}`,
            }))}
          />
          <Alert
            type="info"
            showIcon
            message="创建后将自动回到当前视频行，可继续选择实验阶段并完成分配。"
          />
        </Space>
      </Modal>
      <Modal
        title="编辑 Raw 素材档案"
        open={Boolean(editingRecording)}
        onOk={saveRecordingMetadata}
        onCancel={() => setEditingRecording(undefined)}
        okText="保存档案"
      >
        <Space direction="vertical" style={{ width: '100%' }}>
          <label>显示名称</label>
          <Input
            aria-label="Raw 显示名称"
            value={editDisplayName}
            onChange={event => setEditDisplayName(event.target.value)}
          />
          <label>标签（逗号分隔）</label>
          <Input
            aria-label="Raw 素材标签"
            placeholder="例如：三箱, 批次A, 相机1"
            value={editTags}
            onChange={event => setEditTags(event.target.value)}
          />
          <label>采集说明</label>
          <Input.TextArea
            aria-label="Raw 采集说明"
            rows={4}
            value={editNotes}
            onChange={(event: ChangeEvent<HTMLTextAreaElement>) =>
              setEditNotes(event.target.value)
            }
          />
          <Alert
            type="info"
            showIcon
            message="这里只修改可检索档案，不会重命名或改写原始视频。"
          />
        </Space>
      </Modal>
      <Modal
        title="保存采集记录并批量确认分配"
        open={acquisitionOpen}
        onOk={saveAcquisitionAndAssign}
        onCancel={() => setAcquisitionOpen(false)}
        confirmLoading={busy}
        okText="保存并确认分配"
      >
        <Space direction="vertical" style={{ width: '100%' }}>
          <label>采集记录名称</label>
          <Input
            aria-label="采集记录名称"
            value={acquisitionName}
            onChange={event => setAcquisitionName(event.target.value)}
          />
          <Alert
            type="info"
            showIcon
            message="系统将读取当前表格中已选择的小鼠、实验和槽位。"
            description="每条规则同时保存源原片、时间代码和空间代码。只有匹配唯一规则的子单元才会自动分配；未匹配或冲突项仍保留给人工处理。"
          />
        </Space>
      </Modal>
      <Drawer
        title={`Raw 实验去向${lineageRecording ? ` — ${lineageRecording.display_name || lineageRecording.filename}` : ''}`}
        width={760}
        open={Boolean(lineageRecording)}
        onClose={() => {
          setLineageRecording(undefined)
          setLineage(undefined)
        }}
      >
        {lineage ? (
          <Space direction="vertical" style={{ width: '100%' }} size="middle">
            <Alert
              type={lineage.assignment_count ? 'success' : 'info'}
              showIcon
              message={`已生成 ${lineage.output_count} 个子单元，形成 ${lineage.assignment_count} 条正式实验分配`}
              description="以下关系由原片、预处理产物和逐鼠实验记录的数据库外键共同维护，不依赖文件名。"
            />
            {lineage.outputs.map(output => (
              <Card key={output.id} size="small" title={output.name}>
                {output.assignments.length ? output.assignments.map(assignment => (
                  <Space
                    key={assignment.id}
                    direction="vertical"
                    size={2}
                    style={{ display: 'flex', marginBottom: 10 }}
                  >
                    <Typography.Text strong>
                      小鼠 {assignment.mouse_label} → {assignment.experiment_name}
                    </Typography.Text>
                    <Typography.Text type="secondary">
                      {assignment.paradigm} 第{assignment.repeat_number || '?'}次 ·
                      槽位 {assignment.slot_key}
                      {assignment.session_number ? ` · 第${assignment.session_number}日` : ''}
                      {assignment.trial_number ? ` · 第${assignment.trial_number}轮` : ''}
                    </Typography.Text>
                  </Space>
                )) : <Typography.Text type="secondary">尚未分配到小鼠实验记录</Typography.Text>}
              </Card>
            ))}
          </Space>
        ) : <Empty description="正在读取溯源关系" />}
      </Drawer>
    </div>
  )
}
