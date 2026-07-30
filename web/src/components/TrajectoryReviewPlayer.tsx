import {
  useEffect, useMemo, useRef, useState, type ChangeEvent, type MouseEvent,
} from 'react'
import {
  Alert, Button, Card, Empty, Input, Popconfirm, Select, Slider, Space, Spin,
  Tag, Typography, message,
} from 'antd'
import {
  AimOutlined, CaretRightOutlined, DeleteOutlined, PauseOutlined,
  StepForwardOutlined,
} from '@ant-design/icons'
import {
  applyTrajectoryCorrection,
  getDynamicTrackReview,
  type DynamicTrackPhase,
  type DynamicTrackReview,
} from '../api/workflows'

const { Text } = Typography

function timeLabel(value: number) {
  // Round before splitting minutes, otherwise 599.999… becomes 09:60.0.
  const tenths = Math.round(Math.max(0, Number(value) || 0) * 10)
  const minutes = Math.floor(tenths / 600)
  const seconds = (tenths % 600) / 10
  return `${String(minutes).padStart(2, '0')}:${seconds.toFixed(1).padStart(4, '0')}`
}

function phaseDimensions(phase: DynamicTrackPhase) {
  const maxX = Math.max(
    1,
    ...phase.points.map(point => Number(point[1]) || 0),
  )
  const maxY = Math.max(
    1,
    ...phase.points.map(point => Number(point[2]) || 0),
  )
  return {
    width: phase.width || Math.ceil(maxX + 1),
    height: phase.height || Math.ceil(maxY + 1),
  }
}

function phaseEndPreviewTime(phase?: DynamicTrackPhase) {
  if (!phase) return 0
  return Math.max(0, phase.duration_sec - 1 / Math.max(phase.fps || 1, 1))
}

export default function TrajectoryReviewPlayer({
  experimentId,
  analysisId,
  editable = true,
  onCorrectionSaved,
}: {
  experimentId: number
  analysisId: string
  editable?: boolean
  onCorrectionSaved?: (analysis: any) => void | Promise<void>
}) {
  const [data, setData] = useState<DynamicTrackReview>()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [phaseKey, setPhaseKey] = useState('')
  const [currentTime, setCurrentTime] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [playbackRate, setPlaybackRate] = useState(4)
  const [rangeStart, setRangeStart] = useState(0)
  const [rangeEnd, setRangeEnd] = useState(0)
  const [anchor, setAnchor] = useState<{ frame: number; x: number; y: number }>()
  const [placingAnchor, setPlacingAnchor] = useState(false)
  const [correctionNote, setCorrectionNote] = useState('')
  const [savingCorrection, setSavingCorrection] = useState(false)
  const canvasRef = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    setLoading(true)
    setError('')
    getDynamicTrackReview(experimentId, analysisId)
      .then(next => {
        setData(next)
        setPhaseKey(next.phases[0]?.key || '')
        // Show the complete trajectory initially. Starting at 00:00 only
        // renders a single point and is easily mistaken for missing data.
        setCurrentTime(phaseEndPreviewTime(next.phases[0]))
      })
      .catch((reason: any) => {
        setError(reason?.response?.data?.detail || '无法读取动态轨迹复核数据')
      })
      .finally(() => setLoading(false))
  }, [analysisId, experimentId])

  const phase = useMemo(
    () => data?.phases.find(item => item.key === phaseKey) || data?.phases[0],
    [data, phaseKey],
  )
  const dimensions = useMemo(
    () => phase ? phaseDimensions(phase) : { width: 1280, height: 960 },
    [phase],
  )
  const duration = Math.max(phase?.duration_sec || 0, 0.1)

  useEffect(() => {
    if (!phase) return
    const end = phaseEndPreviewTime(phase)
    setRangeStart(Math.max(0, end - 2))
    setRangeEnd(end)
    setAnchor(undefined)
    setPlacingAnchor(false)
  }, [phaseKey, phase?.key])

  useEffect(() => {
    if (!playing || !phase) return undefined
    const startedAt = performance.now()
    const startedTime = currentTime
    const timer = window.setInterval(() => {
      const elapsed = (performance.now() - startedAt) / 1000 * playbackRate
      const next = Math.min(duration, startedTime + elapsed)
      setCurrentTime(next)
      if (next >= duration) setPlaying(false)
    }, 120)
    return () => window.clearInterval(timer)
  }, [playing, playbackRate, phaseKey, duration])

  useEffect(() => {
    if (!phase || !canvasRef.current) return
    const canvas = canvasRef.current
    canvas.width = dimensions.width
    canvas.height = dimensions.height
    const context = canvas.getContext('2d')
    if (!context) return
    context.clearRect(0, 0, canvas.width, canvas.height)
    context.lineCap = 'round'
    context.lineJoin = 'round'
    context.lineWidth = Math.max(2, dimensions.width / 500)

    const currentFrame = currentTime * phase.fps
    const jumpPairs = new Set(
      phase.jumps.map(item => `${item.from_frame}:${item.to_frame}`),
    )
    let previous: typeof phase.points[number] | undefined
    let latest: typeof phase.points[number] | undefined
    for (const point of phase.points) {
      if (point[0] > currentFrame) break
      if (!point[3] || point[1] === null || point[2] === null) {
        previous = undefined
        continue
      }
      if (
        previous
        && previous[1] !== null
        && previous[2] !== null
        && point[0] - previous[0] <= 1.001
      ) {
        const isJump = jumpPairs.has(`${previous[0]}:${point[0]}`)
        context.beginPath()
        context.strokeStyle = isJump
          ? '#ff3b30'
          : point[4] === 'cage_core' ? '#ff9f0a' : '#ffe000'
        context.lineWidth = isJump
          ? Math.max(4, dimensions.width / 300)
          : Math.max(2, dimensions.width / 500)
        context.moveTo(previous[1], previous[2])
        context.lineTo(point[1], point[2])
        context.stroke()
      }
      previous = point
      latest = point
    }
    const first = phase.points.find(
      point => point[3] && point[1] !== null && point[2] !== null,
    )
    if (first && first[1] !== null && first[2] !== null) {
      context.beginPath()
      context.fillStyle = '#33dc78'
      context.arc(first[1], first[2], Math.max(5, dimensions.width / 160), 0, Math.PI * 2)
      context.fill()
    }
    if (latest && latest[1] !== null && latest[2] !== null) {
      context.beginPath()
      context.fillStyle = '#25d8ff'
      context.arc(latest[1], latest[2], Math.max(5, dimensions.width / 150), 0, Math.PI * 2)
      context.fill()
    }
    for (const entry of phase.entries || []) {
      if (entry.frame > currentFrame) continue
      context.beginPath()
      context.fillStyle = entry.arm === 'open' ? '#ff9f0a' : '#af52de'
      context.arc(entry.x, entry.y, Math.max(7, dimensions.width / 130), 0, Math.PI * 2)
      context.fill()
      context.strokeStyle = '#ffffff'
      context.lineWidth = 2
      context.stroke()
    }
    if (anchor && anchor.frame <= currentFrame) {
      const radius = Math.max(8, dimensions.width / 100)
      context.beginPath()
      context.strokeStyle = '#00e5ff'
      context.lineWidth = Math.max(3, dimensions.width / 350)
      context.arc(anchor.x, anchor.y, radius, 0, Math.PI * 2)
      context.moveTo(anchor.x - radius * 1.4, anchor.y)
      context.lineTo(anchor.x + radius * 1.4, anchor.y)
      context.moveTo(anchor.x, anchor.y - radius * 1.4)
      context.lineTo(anchor.x, anchor.y + radius * 1.4)
      context.stroke()
    }
  }, [anchor, currentTime, dimensions, phase])

  const selectAnchor = (event: MouseEvent<HTMLDivElement>) => {
    if (!placingAnchor || !phase) return
    const bounds = event.currentTarget.getBoundingClientRect()
    const x = (event.clientX - bounds.left) / bounds.width * dimensions.width
    const y = (event.clientY - bounds.top) / bounds.height * dimensions.height
    const frame = Math.max(0, Math.round(currentTime * phase.fps))
    setAnchor({ frame, x, y })
    setRangeStart(currentTime)
    setRangeEnd(Math.max(rangeEnd, Math.min(duration, currentTime + 5)))
    setPlacingAnchor(false)
  }

  const saveCorrection = async (
    operation: 'invalidate_range' | 'retrack_from_anchor',
  ) => {
    if (!phase) return
    if (operation === 'retrack_from_anchor' && !anchor) {
      message.warning('请先停在一帧清晰画面并点击小鼠身体中心')
      return
    }
    const startFrame = Math.max(0, Math.floor(rangeStart * phase.fps))
    const endFrame = Math.max(startFrame, Math.ceil(rangeEnd * phase.fps))
    if (anchor && (anchor.frame < startFrame || anchor.frame > endFrame)) {
      message.warning('锚点必须位于选中的校正区间内')
      return
    }
    setSavingCorrection(true)
    try {
      const next = await applyTrajectoryCorrection(experimentId, analysisId, {
        phase: phase.key,
        operation,
        start_frame: startFrame,
        end_frame: endFrame,
        ...(anchor ? {
          anchor_frame: anchor.frame,
          anchor_x: anchor.x,
          anchor_y: anchor.y,
        } : {}),
        note: correctionNote,
      })
      message.success(operation === 'invalidate_range'
        ? '错误轨迹已标为无效，并生成新的分析版本'
        : '局部重追踪完成，并生成新的分析版本')
      await onCorrectionSaved?.(next)
    } catch (reason: any) {
      message.error(reason?.response?.data?.detail || '轨迹校正失败')
    } finally {
      setSavingCorrection(false)
    }
  }

  const markers = useMemo(() => {
    if (!phase) return []
    return [
      ...phase.jumps.map((item, index) => ({
        type: 'jump' as const,
        frame: item.from_frame,
        label: `跳点 ${index + 1}`,
        detail: item.distance_cm ? `${item.distance_cm.toFixed(1)} cm` : '',
      })),
      ...phase.gaps.map((item, index) => ({
        type: 'gap' as const,
        frame: item.from_frame,
        label: `断轨 ${index + 1}`,
        detail: `${item.frame_count} 帧`,
      })),
      ...(phase.entries || []).map((item, index) => ({
        type: 'entry' as const,
        frame: item.frame,
        label: `${item.arm === 'open' ? '开放臂' : '闭合臂'}进入 ${index + 1}`,
        detail: '',
      })),
    ].sort((left, right) => left.frame - right.frame)
  }, [phase])

  const jumpToNextMarker = () => {
    if (!phase || !markers.length) return
    const currentFrame = currentTime * phase.fps
    const next = markers.find(item => item.frame > currentFrame + 0.5) || markers[0]
    setCurrentTime(Math.min(duration, next.frame / phase.fps))
    setPlaying(false)
  }

  if (loading) {
    return <div className="trajectory-review-loading"><Spin tip="正在读取轨迹与视频" /></div>
  }
  if (error) return <Alert type="error" showIcon message={error} />
  if (!phase || !data?.phases.length) {
    return <Empty description="分析版本中没有可复核的轨迹" />
  }

  const frameUrl = phase.video_available
    ? `/api/v1/workflows/experiments/${experimentId}/analyses/${encodeURIComponent(analysisId)}`
      + `/review-frame?phase=${encodeURIComponent(phase.key)}&at_sec=${currentTime.toFixed(3)}`
    : `/api/v1/workflows/experiments/${experimentId}/calibration-frame`

  return (
    <div className="trajectory-review-player">
      <div className="trajectory-review-toolbar">
        <Space wrap>
          {data.phases.length > 1 && (
            <Select
              aria-label="复核阶段"
              value={phase.key}
              style={{ minWidth: 150 }}
              options={data.phases.map(item => ({ value: item.key, label: item.label }))}
              onChange={value => {
                setPhaseKey(value)
                const nextPhase = data.phases.find(item => item.key === value)
                setCurrentTime(phaseEndPreviewTime(nextPhase))
                setPlaying(false)
              }}
            />
          )}
          <Button
            type="primary"
            icon={playing ? <PauseOutlined /> : <CaretRightOutlined />}
            onClick={() => {
              if (playing) {
                setPlaying(false)
                return
              }
              if (currentTime >= duration - 0.1) setCurrentTime(0)
              setPlaying(true)
            }}
            disabled={!phase.video_available}
          >
            {playing ? '暂停' : '播放轨迹'}
          </Button>
          <Select
            aria-label="播放速度"
            value={playbackRate}
            style={{ width: 105 }}
            options={[0.25, 0.5, 1, 2, 4, 8].map(value => ({
              value,
              label: `${value}×`,
            }))}
            onChange={setPlaybackRate}
          />
          <Button
            icon={<StepForwardOutlined />}
            disabled={!markers.length}
            onClick={jumpToNextMarker}
          >
            下一个异常
          </Button>
        </Space>
        <Text type="secondary">
          {timeLabel(currentTime)} / {timeLabel(duration)}
        </Text>
      </div>

      {!phase.video_available && (
        <Alert
          type="warning"
          showIcon
          message="原视频不可用，当前使用标定背景复核轨迹"
          style={{ marginBottom: 12 }}
        />
      )}
      <div
        className={`trajectory-review-stage${placingAnchor ? ' is-placing-anchor' : ''}`}
        style={{ aspectRatio: `${dimensions.width} / ${dimensions.height}` }}
        onClick={selectAnchor}
      >
        <img src={frameUrl} alt={`${phase.label} 快速视频预览`} />
        <canvas ref={canvasRef} aria-label="随视频逐步绘制的分析轨迹" />
      </div>

      <Slider
        aria-label="轨迹复核时间"
        min={0}
        max={duration}
        step={0.1}
        value={Math.min(currentTime, duration)}
        tooltip={{ formatter: (value?: number) => timeLabel(Number(value || 0)) }}
        onChange={(value: number) => {
          setCurrentTime(Number(value))
          setPlaying(false)
        }}
      />
      <div className="trajectory-review-legend">
        <Space wrap>
          <Tag color="green">起点</Tag>
          <Tag color="cyan">当前位置</Tag>
          <Tag color="gold">正常轨迹</Tag>
          <Tag color="orange">疑似爬笼轨迹</Tag>
          <Tag color="red">跳点</Tag>
          <Text type="secondary">
            断轨不会用连线跨越，拖动时间轴可逐帧检查。
          </Text>
        </Space>
      </div>
      {editable && (
        <Card
          size="small"
          title="轨迹检查与校正"
          className="trajectory-correction-panel"
        >
          <Alert
            type="info"
            showIcon
            message="校正会生成新版本，不会修改原始轨迹"
            description="删除误追踪时选择时间区间；修复断轨时停在能看清小鼠的一帧，点击“放置锚点”后再点击小鼠身体中心。"
            style={{ marginBottom: 12 }}
          />
          <Space wrap style={{ marginBottom: 10 }}>
            <Button onClick={() => setRangeStart(Math.min(currentTime, rangeEnd))}>
              当前时间设为起点
            </Button>
            <Button onClick={() => setRangeEnd(Math.max(currentTime, rangeStart))}>
              当前时间设为终点
            </Button>
            <Button
              type={placingAnchor ? 'primary' : 'default'}
              icon={<AimOutlined />}
              onClick={() => {
                setPlaying(false)
                setPlacingAnchor(current => !current)
              }}
            >
              {placingAnchor ? '请点击小鼠身体中心' : '放置重追踪锚点'}
            </Button>
            {anchor && (
              <Tag color="cyan">
                锚点 {timeLabel(anchor.frame / phase.fps)} · ({anchor.x.toFixed(0)}, {anchor.y.toFixed(0)})
              </Tag>
            )}
          </Space>
          <Slider
            range
            aria-label="轨迹校正时间区间"
            min={0}
            max={duration}
            step={Math.max(0.01, 1 / phase.fps)}
            value={[Math.min(rangeStart, rangeEnd), Math.max(rangeStart, rangeEnd)]}
            tooltip={{ formatter: (value?: number) => timeLabel(Number(value || 0)) }}
            onChange={values => {
              setRangeStart(Number(values[0]))
              setRangeEnd(Number(values[1]))
            }}
          />
          <Text type="secondary">
            校正区间：{timeLabel(rangeStart)}–{timeLabel(rangeEnd)}
          </Text>
          <Input.TextArea
            value={correctionNote}
            placeholder="可选：记录误追踪原因，未来可作为训练集难例标签"
            autoSize={{ minRows: 2, maxRows: 3 }}
            onChange={(event: ChangeEvent<HTMLTextAreaElement>) => (
              setCorrectionNote(event.target.value)
            )}
            style={{ marginTop: 10, marginBottom: 10 }}
          />
          <Space wrap>
            <Popconfirm
              title="将选中区间标为无效轨迹？"
              description="指标会使用校正后的有效轨迹重新计算。"
              okText="确认校正"
              cancelText="取消"
              onConfirm={() => saveCorrection('invalidate_range')}
            >
              <Button danger icon={<DeleteOutlined />} loading={savingCorrection}>
                标记为错误轨迹
              </Button>
            </Popconfirm>
            <Button
              type="primary"
              icon={<AimOutlined />}
              disabled={!anchor}
              loading={savingCorrection}
              onClick={() => saveCorrection('retrack_from_anchor')}
            >
              从锚点局部重追踪
            </Button>
          </Space>
        </Card>
      )}
      {!!markers.length && (
        <Card size="small" title={`异常导航（${markers.length}）`} className="trajectory-review-markers">
          <Space wrap>
            {markers.slice(0, 60).map((item, index) => (
              <Button
                key={`${item.type}-${item.frame}-${index}`}
                size="small"
                danger={item.type === 'jump'}
                onClick={() => {
                  setCurrentTime(Math.min(duration, item.frame / phase.fps))
                  setPlaying(false)
                }}
              >
                {item.label} · {timeLabel(item.frame / phase.fps)}
                {item.detail ? ` · ${item.detail}` : ''}
              </Button>
            ))}
          </Space>
        </Card>
      )}
    </div>
  )
}
