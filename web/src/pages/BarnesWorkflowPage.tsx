import { useEffect, useMemo, useState, type ComponentType } from 'react'
import dayjs from 'dayjs'
import { useNavigate, useParams } from 'react-router-dom'
import {
  Alert, Button, Card, Col, Descriptions, Empty, Input,
  message, Row, Select, Space, Statistic, Steps, Switch, Table, Tag, Typography,
} from 'antd'
import {
  ArrowLeftOutlined, FolderOpenOutlined,
  PlayCircleOutlined, SaveOutlined,
} from '@ant-design/icons'
import { getExperiment, listExperimentMice } from '../api/experiments'
import type { Mouse } from '../api/mice'
import {
  BarnesHole, BarnesVideoRow, confirmBarnesImport,
  getBarnesResults, previewBarnesImport, saveBarnesCalibration,
} from '../api/barnes'
import {
  analyzeWorkflow, getExperimentReadiness, getWorkflow, getWorkflowResults,
} from '../api/workflows'
import CalibrationEditor from '../components/CalibrationEditor'
import TrajectoryReviewPlayer from '../components/TrajectoryReviewPlayer'

const { Title, Text, Paragraph } = Typography
const GridCol = Col as ComponentType<any>

const labels = ['导入与整理', '迷宫标定', '分析方案', '轨迹预览', '结果']

function defaultHoles(): BarnesHole[] {
  return Array.from({ length: 20 }, (_, index) => {
    const angle = index / 20 * Math.PI * 2 - Math.PI / 2
    return {
      number: index + 1,
      cx: 640 + Math.cos(angle) * 350,
      cy: 480 + Math.sin(angle) * 350,
      radius: 24,
    }
  })
}

export default function BarnesWorkflowPage() {
  const { experimentId } = useParams<{ experimentId: string }>()
  const id = Number(experimentId)
  const navigate = useNavigate()
  const [experiment, setExperiment] = useState<any>()
  const [step, setStep] = useState(0)
  const [maxReachableStep, setMaxReachableStep] = useState(0)
  const [folderPath, setFolderPath] = useState('')
  const [rows, setRows] = useState<BarnesVideoRow[]>([])
  const [experimentMice, setExperimentMice] = useState<Mouse[]>([])
  const [summary, setSummary] = useState<Record<string, number>>({})
  const [loading, setLoading] = useState(false)
  const [workflow, setWorkflow] = useState<any>()
  const [selectedMouse, setSelectedMouse] = useState('')
  const [targetHoles, setTargetHoles] = useState<Record<string, number>>({})
  const [saveAsDefault, setSaveAsDefault] = useState(false)
  const [calibrationStage, setCalibrationStage] = useState(0)
  const [calibrationConfig, setCalibrationConfig] = useState<Record<string, any>>({
    arena: { cx: 640, cy: 480, radius: 350, rx: 350, ry: 300 },
    holes: defaultHoles(),
    pixel2cm: 0.16,
  })
  const [analysis, setAnalysis] = useState<any>()
  const [results, setResults] = useState<any>({ analyses: [], review_events: [], audit_log: [] })

  const holes = calibrationConfig.holes as BarnesHole[]
  const mice = useMemo(
    () => Array.from(new Set(rows.map(row => row.mouse_label).filter(Boolean))),
    [rows],
  )
  const hasAssignedVideos = rows.some(
    (row: any) => row.preprocess_output_id || String(row.id).startsWith('preprocessed-'),
  )
  const selectedTarget = targetHoles[selectedMouse] || 1
  const acceptedAnalyses = (results.analyses || []).filter((item: any) => (
    ['available', 'accepted'].includes(item.review_status)
  ))
  const resultAnalysis = [...acceptedAnalyses].reverse().find(
    (item: any) => (item.mouse_label || item.subject_label) === selectedMouse,
  ) || acceptedAnalyses[acceptedAnalyses.length - 1]
  const qualityEvents = (results.review_events || []).filter((event: any) => (
    event.analysis_id === resultAnalysis?.id
    && ['flagged', 'informational'].includes(event.status)
  ))
  const observationResults = resultAnalysis?.observation_results || []
  const resultIndicators = observationResults[0]?.indicators || resultAnalysis?.indicators || {}
  const resultMouseLabel = resultAnalysis?.mouse_label || resultAnalysis?.subject_label || selectedMouse
  const resultRows = observationResults.length
    ? observationResults.map((item: any) => ({
      id: item.context?.observation_key,
      mouse_label: resultMouseLabel,
      video_id: item.context?.observation_key,
      ...item.context,
      indicators: item.indicators,
      tracking_qc: resultAnalysis?.tracking_qc,
    }))
    : acceptedAnalyses

  const refresh = async () => {
    const [rawWorkflow, nextResults] = await Promise.all([
      getWorkflow(id),
      getWorkflowResults(id).catch(() => getBarnesResults(id)),
    ])
    const workflowMouseId = (rawWorkflow.videos || []).find(
      (video: any) => video.mouse_id,
    )?.mouse_id
    const readiness = workflowMouseId
      ? await getExperimentReadiness(id, workflowMouseId).catch(() => null)
      : null
    const unitByOutput = new Map(
      (readiness?.observation_units || []).map((unit: any) => [
        Number(unit.preprocess_output_id),
        unit,
      ]),
    )
    const nextWorkflow = {
      ...rawWorkflow,
      videos: (rawWorkflow.videos || []).map((video: any) => ({
        ...video,
        mouse_label: video.mouse_label || video.subject_label,
        day_index: unitByOutput.get(Number(video.preprocess_output_id))?.session_number,
        trial_in_day: unitByOutput.get(Number(video.preprocess_output_id))?.trial_number,
      })),
      calibrations: Object.fromEntries(
        Object.entries(rawWorkflow.calibrations || {}).map(
          ([scope, value]: [string, any]) => [scope, value?.config || value],
        ),
      ),
    }
    setWorkflow(nextWorkflow)
    setSummary({
      video_count: nextWorkflow.videos.length,
      mouse_count: new Set(
        nextWorkflow.videos.map((video: any) => video.mouse_label),
      ).size,
      training_count: nextWorkflow.videos.filter(
        (video: any) => video.phase === 'training',
      ).length,
      probe_count: nextWorkflow.videos.filter(
        (video: any) => video.phase === 'probe',
      ).length,
      needs_confirmation: 0,
    })
    setResults({
      ...nextResults,
      analyses: (nextResults.analyses || []).map((item: any) => ({
        ...item,
        mouse_label: item.mouse_label || item.subject_label,
      })),
    })
    const stateStep: Record<string, number> = {
      imported: 1,
      calibrated: 2,
      review_pending: 3,
      completed: 4,
    }
    const reachable = stateStep[nextWorkflow.state] ?? 0
    setMaxReachableStep(current => Math.max(current, reachable))
    if (reachable > step) setStep(reachable)
    if (
      nextWorkflow.calibration_template
      && !Object.keys(nextWorkflow.calibrations || {}).length
    ) {
      setCalibrationConfig(nextWorkflow.calibration_template)
    }
    if (nextWorkflow.videos?.length) {
      setRows(nextWorkflow.videos)
      const labelsFromManifest = Array.from(
        new Set(nextWorkflow.videos.map((row: BarnesVideoRow) => row.mouse_label)),
      ) as string[]
      const targets: Record<string, number> = {}
      labelsFromManifest.forEach(label => {
        targets[label] = nextWorkflow.calibrations?.[label]?.target_hole || 1
      })
      setTargetHoles(targets)
      setSelectedMouse(current => current || labelsFromManifest[0] || '')
    }
  }

  useEffect(() => {
    if (!id) return
    getExperiment(id).then(setExperiment).catch(() => message.error('实验不存在'))
    listExperimentMice(id).then(setExperimentMice).catch(() => setExperimentMice([]))
    refresh().catch(() => undefined)
  }, [id])

  // A Barnes record normally belongs to one mouse. Bind every imported trial to
  // that mouse automatically so nested trial filenames do not require repetitive
  // selections and persisted observations retain a complete mouse association.
  useEffect(() => {
    if (experimentMice.length !== 1 || !rows.length) return
    const mouse = experimentMice[0]
    if (rows.every(row => row.mouse_id === mouse.id && row.mouse_label === mouse.mouse_id)) return
    setRows(current => current.map(row => ({
      ...row,
      mouse_id: row.mouse_id || mouse.id,
      mouse_label: row.mouse_id ? row.mouse_label : mouse.mouse_id,
    })))
    setSelectedMouse(current => current || mouse.mouse_id)
  }, [experimentMice, rows])

  useEffect(() => {
    const saved = workflow?.calibrations?.[selectedMouse]
    if (saved?.holes?.length) {
      const savedArena = saved.arena || {}
      const fallbackRadius = Number(savedArena.radius || 350)
      setCalibrationConfig({
        arena: {
          ...savedArena,
          rx: Number(savedArena.rx || fallbackRadius),
          ry: Number(savedArena.ry || fallbackRadius),
        },
        holes: saved.holes,
        pixel2cm: saved.pixel2cm,
        _canvas: saved.canvas_size || saved._canvas,
        scale_line: saved.scale_line,
      })
    }
  }, [selectedMouse, workflow])

  const preview = async () => {
    if (!folderPath.trim()) return message.warning('请先选择或输入视频文件夹')
    setLoading(true)
    try {
      const data = await previewBarnesImport(id, [folderPath.trim()])
      setRows(data.rows)
      setSummary(data.summary)
      const labelsFromRows = Array.from(new Set(data.rows.map(row => row.mouse_label)))
      setSelectedMouse(labelsFromRows[0] || '')
      setTargetHoles(Object.fromEntries(labelsFromRows.map(label => [label, 1])))
      if (!data.rows.length) message.warning('该文件夹中没有可识别的视频')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '读取文件夹失败')
    } finally {
      setLoading(false)
    }
  }

  const confirmImport = async () => {
    if (!experiment || !rows.length) return
    setLoading(true)
    try {
      await confirmBarnesImport(id, experiment.project_id, rows)
      await refresh()
      setStep(1)
      setMaxReachableStep(current => Math.max(current, 1))
      message.success('视频已加入项目')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '导入失败')
    } finally {
      setLoading(false)
    }
  }

  const saveCalibration = async () => {
    if (!selectedMouse) return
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
    setLoading(true)
    try {
      await saveBarnesCalibration(
        id,
        selectedMouse,
        selectedTarget,
        holes,
        {},
        {
          arena: calibrationConfig.arena,
          pixel2cm: calibrationConfig.pixel2cm,
          saveAsDefault,
          canvasSize: calibrationConfig._canvas,
          scaleLine: calibrationConfig.scale_line,
        },
      )
      await refresh()
      const index = mice.indexOf(selectedMouse)
      if (index < mice.length - 1) {
        setSelectedMouse(mice[index + 1])
        message.success('已保存，继续设置下一只小鼠')
      } else {
        setStep(2)
        setMaxReachableStep(current => Math.max(current, 2))
        message.success('全部标定已保存')
      }
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '保存标定失败')
    } finally {
      setLoading(false)
    }
  }

  const runAnalysis = async () => {
    if (!selectedMouse) {
      return message.warning('请选择小鼠并输入姿态追踪 CSV 路径')
    }
    setLoading(true)
    try {
      const selectedRecord = experimentMice.find(
        mouse => mouse.mouse_id === selectedMouse,
      )
      const next = await analyzeWorkflow(
        id,
        selectedMouse,
        selectedRecord?.id || null,
        { trackingMode: 'assigned_video' },
      )
      setAnalysis(next)
      await refresh()
      setStep(3)
      setMaxReachableStep(current => Math.max(current, 4))
      message.success('分析完成')
    } catch (error: any) {
      message.error(error?.response?.data?.detail || '分析失败')
    } finally {
      setLoading(false)
    }
  }

  const importColumns: any[] = [
    { title: '日期', dataIndex: 'recorded_date', width: 115 },
    {
      title: '小鼠', dataIndex: 'mouse_label', width: 145,
      render: (value: string, row: BarnesVideoRow) => (
        <Input
          size="small"
          value={value}
          onChange={event => setRows(current => current.map(item => (
            item.id === row.id
              ? { ...item, mouse_label: event.target.value, recognition_status: 'confirmed' }
              : item
          )))}
        />
      ),
    },
    {
      title: '鼠库绑定', dataIndex: 'mouse_id', width: 180,
      render: (value: number | null, row: BarnesVideoRow) => (
        <Select
          allowClear
          size="small"
          value={value || undefined}
          placeholder="选择实验小鼠"
          style={{ width: 165 }}
          options={experimentMice.map(mouse => ({
            value: mouse.id,
            label: `${mouse.mouse_id} · ${mouse.genotype || '—'}`,
          }))}
          onChange={mouseId => {
            const mouse = experimentMice.find(item => item.id === mouseId)
            if (mouse) {
              setSelectedMouse(current => current === row.mouse_label ? mouse.mouse_id : current)
            }
            setRows(current => current.map(item => (
              item.id === row.id
                ? { ...item, mouse_id: mouseId || null, mouse_label: mouse?.mouse_id || item.mouse_label }
                : item
            )))
          }}
        />
      ),
    },
    {
      title: '阶段', dataIndex: 'phase', width: 100,
      render: (value: string) => value === 'probe' ? <Tag color="purple">空间探索</Tag> : <Tag color="cyan">训练</Tag>,
    },
    { title: '实验日', dataIndex: 'day_index', width: 90, render: (value: number) => `D${value}` },
    { title: '试次', dataIndex: 'trial_in_day', width: 80, render: (value: number | null) => value || '—' },
    { title: '文件', dataIndex: 'file_name', ellipsis: true },
    {
      title: '状态', dataIndex: 'recognition_status', width: 100,
      render: (value: string) => value === 'needs_confirmation'
        ? <Tag color="orange">需确认</Tag> : <Tag color="green">已识别</Tag>,
    },
  ]

  return (
    <div className="barnes-workflow">
      <div className="workflow-heading">
        <Space>
          <Button
            type="text"
            icon={<ArrowLeftOutlined />}
            onClick={() => navigate(
              experiment ? `/colony?project_id=${experiment.project_id}` : '/colony',
            )}
          />
          <div>
            <Title level={3} style={{ margin: 0 }}>{experiment?.name || 'Barnes 迷宫'}</Title>
            <Text type="secondary">本机项目 · 数据不会上传</Text>
          </div>
        </Space>
        <Tag color="cyan">BARNES</Tag>
      </div>

      <Card className="workflow-steps">
        <Steps
          current={step}
          items={labels.map(label => ({ title: label }))}
          onChange={next => setStep(next)}
        />
      </Card>

      {step === 0 && (
        <Card title="导入与整理实验视频">
          {hasAssignedVideos && (
            <Alert
              type="success"
              showIcon
              message="已读取预处理分配结果"
              description={`当前小鼠实验记录已有 ${rows.length} 个视频子单元，无需再次导入视频或 CSV。`}
              style={{ marginBottom: 18 }}
            />
          )}
          <Paragraph
            type="secondary"
            style={{ display: hasAssignedVideos ? 'none' : undefined }}
          >
            选择包含 Barnes 视频的文件夹。系统会自动识别小鼠、日期、训练日、试次和探索期。
          </Paragraph>
          <Space.Compact style={{
            width: '100%',
            maxWidth: 820,
            display: hasAssignedVideos ? 'none' : undefined,
          }}>
            <Input
              prefix={<FolderOpenOutlined />}
              placeholder="例如 D:\Barnes\1het-m-1"
              value={folderPath}
              onChange={event => setFolderPath(event.target.value)}
              onPressEnter={preview}
            />
            <Button type="primary" onClick={preview} loading={loading}>读取文件夹</Button>
          </Space.Compact>

          {rows.length > 0 && (
            <>
              <Row gutter={12} style={{ margin: '20px 0 14px' }}>
                <GridCol span={6}><Card size="small"><Statistic title="视频" value={summary.video_count || rows.length} suffix="个" /></Card></GridCol>
                <GridCol span={6}><Card size="small"><Statistic title="小鼠" value={summary.mouse_count || mice.length} suffix="只" /></Card></GridCol>
                <GridCol span={6}><Card size="small"><Statistic title="训练" value={summary.training_count || 0} suffix="次" /></Card></GridCol>
                <GridCol span={6}><Card size="small"><Statistic title="需确认" value={summary.needs_confirmation || 0} suffix="项" /></Card></GridCol>
              </Row>
              <Table
                size="small"
                rowKey="id"
                columns={importColumns}
                dataSource={rows}
                pagination={{ pageSize: 8 }}
                scroll={{ x: 850 }}
              />
              <div
                className="workflow-actions"
                style={{ display: hasAssignedVideos ? 'none' : undefined }}
              >
                <Text type="secondary">导入时同盘默认硬链接，跨盘默认复制</Text>
                <Button type="primary" onClick={confirmImport} loading={loading}>确认并开始标定</Button>
              </div>
              {hasAssignedVideos && (
                <div className="workflow-actions">
                  <Text type="secondary">
                    输入已由预处理分配确认，可直接进入下一步。
                  </Text>
                  <Button type="primary" onClick={() => setStep(1)}>
                    进入迷宫标定
                  </Button>
                </div>
              )}
            </>
          )}
        </Card>
      )}

      {step === 1 && (
        <Card title="逐鼠确认逃生洞">
          <Steps
            size="small"
            current={calibrationStage}
            items={[
              { title: '设置迷宫区域与逃生洞' },
              { title: '绘制比例标尺' },
            ]}
            style={{ maxWidth: 680, marginBottom: 20 }}
          />
          <Alert
            type="info"
            showIcon
            message={calibrationStage === 0
              ? '每只小鼠可设置不同逃生洞'
              : '设置 Barnes 迷宫空间比例尺'}
            description={calibrationStage === 0
              ? '当前设置默认用于该鼠全部训练视频；单视频覆盖可在高级设置中添加。'
              : '沿迷宫中真实长度已知的边缘画线，并输入对应厘米数。'}
            style={{ marginBottom: 20 }}
          />
          <Row gutter={24}>
            <GridCol xs={24} lg={15}>
              <CalibrationEditor
                experimentId={id}
                paradigm="BARNES"
                value={calibrationConfig}
                systemDefault={{
                  arena: { cx: 640, cy: 480, radius: 350, rx: 350, ry: 300 },
                  holes: defaultHoles(),
                  pixel2cm: 0.16,
                }}
                onChange={setCalibrationConfig}
                mode={calibrationStage === 0 ? 'regions' : 'scale'}
              />
            </GridCol>
            <GridCol xs={24} lg={9}>
              <Space direction="vertical" size="large" style={{ width: '100%' }}>
                <div>
                  <Text strong>当前小鼠</Text>
                  <Select
                    style={{ width: '100%', marginTop: 8 }}
                    value={selectedMouse}
                    onChange={setSelectedMouse}
                    options={mice.map(mouse => ({
                      label: `${mouse} · ${targetHoles[mouse] || 1} 号洞`,
                      value: mouse,
                    }))}
                  />
                </div>
                <Card className="target-hole-card">
                  <Text type="secondary">已选逃生洞</Text>
                  <div><strong>{selectedTarget}</strong> 号洞</div>
                  <Text type="secondary">应用于 {selectedMouse} 的全部训练视频</Text>
                </Card>
                <div>
                  <Text strong>逃生洞编号</Text>
                  <Select
                    aria-label="逃生洞编号"
                    style={{ width: '100%', marginTop: 8 }}
                    value={selectedTarget}
                    onChange={target => setTargetHoles(current => ({
                      ...current,
                      [selectedMouse]: target,
                    }))}
                    options={holes.map(hole => ({
                      value: hole.number,
                      label: `${hole.number} 号洞`,
                    }))}
                  />
                </div>
                <Descriptions column={1} size="small" bordered>
                  <Descriptions.Item label="洞数">20（可自定义）</Descriptions.Item>
                  <Descriptions.Item label="开始">中央起始罩移除</Descriptions.Item>
                  <Descriptions.Item label="结束">全身进入逃生箱</Descriptions.Item>
                  <Descriptions.Item label="未逃生">300 秒截尾</Descriptions.Item>
                </Descriptions>
                {calibrationStage === 1 && (
                  <Space>
                    <Switch checked={saveAsDefault} onChange={setSaveAsDefault} />
                    <Text>保存为该项目 Barnes 默认标定</Text>
                  </Space>
                )}
                <Space style={{ display: 'flex' }}>
                  {calibrationStage === 1 && (
                    <Button onClick={() => setCalibrationStage(0)}>返回区域设置</Button>
                  )}
                  <Button
                    type="primary"
                    icon={calibrationStage === 1 ? <SaveOutlined /> : undefined}
                    block
                    onClick={calibrationStage === 0
                      ? () => setCalibrationStage(1)
                      : saveCalibration}
                    loading={loading}
                  >
                    {calibrationStage === 0 ? '下一步：设置标尺' : '保存当前小鼠标定'}
                  </Button>
                </Space>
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
            message="Barnes 标准方案已准备好"
            description="关键点：鼻尖、头部、躯干、尾根；事件：开始、洞口访问、首次目标洞访问和逃生。"
            style={{ marginBottom: 20 }}
          />
          <div className="analysis-recipe">
            {['视频质量检查', '姿态追踪', '行为事件识别', '指标与质控'].map((label, index) => (
              <div key={label}>
                <span>{index + 1}</span>
                <div><strong>{label}</strong><small>{index === 1 ? '可接入 DeepLabCut / SLEAP / 外部 Agent' : '自动执行'}</small></div>
                <Tag color={index === 1 ? 'blue' : 'green'}>{index === 1 ? '模型接口' : '自动'}</Tag>
              </div>
            ))}
          </div>
          <div style={{ display: 'none' }}>
            <Text strong>姿态追踪 CSV</Text>
            <Paragraph type="secondary">请选择由姿态追踪流程生成的关键点 CSV 文件。</Paragraph>
            <Space.Compact style={{ width: '100%' }}>
              <Select
                value={selectedMouse}
                onChange={setSelectedMouse}
                options={mice.map(mouse => ({ label: mouse, value: mouse }))}
                style={{ width: 200 }}
              />
              <Input
                placeholder="CSV 路径"
                style={{ display: 'none' }}
              />
              <Button type="primary" icon={<PlayCircleOutlined />} onClick={runAnalysis} loading={loading}>
                开始分析
              </Button>
            </Space.Compact>
          </div>
          <div style={{ marginTop: 24 }}>
            <Text strong>使用已分配的预处理视频</Text>
            <Paragraph type="secondary">
              系统直接读取该小鼠实验记录下的 12 个训练轮次和 1 个 probe，
              自动生成追踪结果并逐轮计算，无需上传或填写 CSV。
            </Paragraph>
            <Space.Compact style={{ width: '100%' }}>
              <Select
                value={selectedMouse}
                onChange={setSelectedMouse}
                options={mice.map(mouse => ({ label: mouse, value: mouse }))}
                style={{ width: 200 }}
              />
              <Button
                type="primary"
                icon={<PlayCircleOutlined />}
                onClick={runAnalysis}
                loading={loading}
              >
                开始自动追踪与分析
              </Button>
            </Space.Compact>
          </div>
        </Card>
      )}

      {step === 3 && (
        <Card title="轨迹预览与质量检查">
          <Alert
            type="info"
            showIcon
            message="分析结果已经保存，轨迹预览不会阻断结果和绘图"
            description="检查轨迹是否与小鼠同步并位于迷宫台面。若存在明显异常，请返回修改参数后重跑；系统会保存新版本并刷新当前结果。"
            style={{ marginBottom: 18 }}
          />
          {resultAnalysis ? (
            <Row gutter={20}>
              <GridCol xs={24} lg={16}>
                <TrajectoryReviewPlayer
                  experimentId={id}
                  analysisId={resultAnalysis.id}
                  editable={false}
                />
              </GridCol>
              <GridCol xs={24} lg={8}>
                <Space direction="vertical" style={{ width: '100%' }}>
                  <Descriptions column={1} size="small" bordered>
                    <Descriptions.Item label="小鼠">{resultAnalysis.mouse_label}</Descriptions.Item>
                    <Descriptions.Item label="结果状态">
                      <Tag color="green">已保存并可用于绘图</Tag>
                    </Descriptions.Item>
                    <Descriptions.Item label="运行时间">
                      {resultAnalysis.created_at
                        ? dayjs(resultAnalysis.created_at).format('YYYY-MM-DD HH:mm:ss')
                        : '未记录'}
                    </Descriptions.Item>
                    <Descriptions.Item label="分析版本">
                      v{resultAnalysis.analysis_revision || acceptedAnalyses.length}
                    </Descriptions.Item>
                    <Descriptions.Item label="质控提示">
                      {qualityEvents.filter((event: any) => event.status === 'flagged').length
                        ? <Tag color="orange">发现质量提示</Tag>
                        : <Tag color="green">未发现明显异常</Tag>}
                    </Descriptions.Item>
                  </Descriptions>
                  {qualityEvents.filter((event: any) => event.status === 'flagged').map((event: any) => (
                    <Alert
                      key={event.id}
                      type="warning"
                      showIcon
                      message={event.type === 'tracking_jump'
                        ? `检测到 ${event.value?.jump_count || 0} 个轨迹跳点`
                        : `${event.type} 质量提示`}
                    />
                  ))}
                  <Button type="primary" block onClick={() => setStep(4)}>查看结果</Button>
                  <Button block onClick={() => setStep(2)}>调整参数并重新运行</Button>
                </Space>
              </GridCol>
            </Row>
          ) : (
            <Empty description="尚未生成可预览的轨迹" />
          )}
        </Card>
      )}

      {step === 4 && (
        <Card title="Barnes 分析结果">
          {!resultAnalysis ? (
            <Empty description="尚无可用的分析结果" />
          ) : (
            <>
              <Alert
                type="success"
                showIcon
                message="分析结果已保存，可继续统计绘图"
                description={
                  `小鼠 ${resultAnalysis.mouse_label} · `
                  + `运行时间 ${resultAnalysis.created_at ? dayjs(resultAnalysis.created_at).format('YYYY-MM-DD HH:mm:ss') : '未记录'} · `
                  + `分析版本 v${resultAnalysis.analysis_revision || acceptedAnalyses.length} · `
                  + `${resultAnalysis.is_latest_revision === false ? '历史版本' : '当前最新结果'}。`
                }
                style={{ marginBottom: 18 }}
              />
              <Row gutter={12} style={{ marginBottom: 20 }}>
                {[
                  ['逃生潜伏期', resultAnalysis.indicators.escape_latency_sec, '秒'],
                  ['路径长度', resultAnalysis.indicators.path_length_cm, 'cm'],
                  ['错误洞访问', resultAnalysis.indicators.total_errors, '次'],
                  ['目标象限停留', resultAnalysis.indicators.target_quadrant_percent, '%'],
                ].map(([title, value, suffix]) => (
                  <GridCol xs={12} lg={6} key={String(title)}>
                    <Card size="small">
                      <Statistic title={title} value={Number(value || 0)} precision={1} suffix={suffix} />
                    </Card>
                  </GridCol>
                ))}
              </Row>
              <Row gutter={[20, 20]} style={{ marginBottom: 20 }} className="result-visualizations">
                <GridCol xs={24} lg={12}>
                  <Card size="small" title="完整静态搜索轨迹">
                    <img
                      src={`/api/v1/workflows/experiments/${id}/analyses/${resultAnalysis.id}/trajectory-preview`}
                      alt="Barnes 最终轨迹图"
                    />
                    <Space wrap style={{ marginTop: 12 }}>
                      <Tag color="green">当前分析版本</Tag>
                      <Tag>
                        运行于 {resultAnalysis.created_at
                          ? dayjs(resultAnalysis.created_at).format('YYYY-MM-DD HH:mm:ss')
                          : '未记录'}
                      </Tag>
                      <Tag color={resultAnalysis.is_latest_revision === false ? 'orange' : 'blue'}>
                        v{resultAnalysis.analysis_revision || acceptedAnalyses.length}
                        {resultAnalysis.is_latest_revision === false ? ' · 历史' : ' · 最新'}
                      </Tag>
                      {resultAnalysis.tracking_qc?.status === 'warning' ? (
                        <Tag color="orange">
                          检测到 {resultAnalysis.tracking_qc.jump_count} 个跳点
                        </Tag>
                      ) : (
                        <Tag color="green">未检测到轨迹跳点</Tag>
                      )}
                    </Space>
                  </Card>
                </GridCol>
                <GridCol xs={24} lg={12}>
                  <Card size="small" title="活动热度图">
                    <img
                      src={`/api/v1/workflows/experiments/${id}/analyses/${resultAnalysis.id}/heatmap`}
                      alt="Barnes 活动位置热度图"
                    />
                    <Paragraph type="secondary" style={{ margin: '12px 0 0' }}>
                      暖色表示停留密度较高；断轨区间不会被自动补线。
                    </Paragraph>
                  </Card>
                </GridCol>
                <GridCol xs={24}>
                  <Card size="small" title="结果摘要">
                    <Descriptions column={1} size="small" bordered>
                      <Descriptions.Item label="小鼠">
                        {resultAnalysis.mouse_label}
                      </Descriptions.Item>
                      <Descriptions.Item label="逃生状态">
                        {resultAnalysis.indicators.escaped ? '成功逃生' : '达到截尾时间'}
                      </Descriptions.Item>
                      <Descriptions.Item label="搜索策略">
                        {resultAnalysis.indicators.search_strategy}
                      </Descriptions.Item>
                      <Descriptions.Item label="目标洞">
                        {targetHoles[resultAnalysis.mouse_label] || 1} 号洞
                      </Descriptions.Item>
                      <Descriptions.Item label="分析版本">
                        v{resultAnalysis.analysis_revision || acceptedAnalyses.length}
                      </Descriptions.Item>
                      <Descriptions.Item label="运行时间">
                        {resultAnalysis.created_at
                          ? dayjs(resultAnalysis.created_at).format('YYYY-MM-DD HH:mm:ss')
                          : '未记录'}
                      </Descriptions.Item>
                    </Descriptions>
                  </Card>
                </GridCol>
              </Row>
              <Table
                rowKey="id"
                dataSource={resultRows}
                pagination={false}
                columns={[
                  { title: '小鼠', dataIndex: 'mouse_label' },
                  { title: '视频', dataIndex: 'video_id', render: (value: string | null) => value || '—' },
                  { title: '逃生', render: (_: unknown, row: any) => row.indicators.escaped ? <Tag color="green">成功</Tag> : <Tag>截尾</Tag> },
                  { title: '潜伏期(s)', render: (_: unknown, row: any) => row.indicators.escape_latency_sec.toFixed(2) },
                  { title: '首次目标洞(s)', render: (_: unknown, row: any) => row.indicators.first_target_latency_sec?.toFixed(2) || '—' },
                  { title: '搜索策略', render: (_: unknown, row: any) => row.indicators.search_strategy },
                  { title: '质控', render: (_: unknown, row: any) => row.tracking_qc?.status === 'warning' ? <Tag color="orange">有提示</Tag> : <Tag color="green">正常</Tag> },
                ]}
              />
            </>
          )}
        </Card>
      )}
    </div>
  )
}
