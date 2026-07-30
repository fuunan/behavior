import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Alert, Button, Card, Empty, InputNumber, Space, Spin, Tag, Typography,
} from 'antd'
import {
  DeleteOutlined, PauseOutlined, PlayCircleOutlined, PlusOutlined, ReloadOutlined,
} from '@ant-design/icons'
import {
  getRecordingPreviewManifest,
  type PreviewCandidate, type RawRecording, type RecordingPreviewManifest,
} from '../api/preprocessing'

const { Text } = Typography

function formatTime(value: number) {
  const safe = Math.max(0, Number(value) || 0)
  const minutes = Math.floor(safe / 60)
  return `${String(minutes).padStart(2, '0')}:${(safe - minutes * 60).toFixed(1).padStart(4, '0')}`
}

function parseSegments(value: string) {
  return value.split(/\r?\n/).map(line => line.trim()).filter(Boolean).flatMap(line => {
    const [label, start, end] = line.split(',').map(item => item.trim())
    const startSec = Number(start)
    const endSec = Number(end)
    return Number.isFinite(startSec) && Number.isFinite(endSec) && endSec > startSec
      ? [{ label: label || 'T', startSec, endSec }]
      : []
  })
}

function serializeSegments(
  segments: Array<{ label: string; startSec: number; endSec: number }>,
) {
  return segments
    .sort((left, right) => left.startSec - right.startSec)
    .map((item, index) => (
      `${item.label || `T${String(index + 1).padStart(2, '0')}`},${item.startSec.toFixed(3)},${item.endSec.toFixed(3)}`
    ))
    .join('\n')
}

export default function PreprocessTimeline({
  recording,
  value,
  onChange,
}: {
  recording: RawRecording
  value: string
  onChange: (value: string) => void
}) {
  const [manifest, setManifest] = useState<RecordingPreviewManifest>()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [time, setTime] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(4)
  const storageKey = `behaviorapp.preprocessing.cuts.${recording.id}`
  const [segments, setSegments] = useState(() => parseSegments(value))
  const [cuts, setCuts] = useState<number[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey) || 'null')
      return Array.isArray(saved) ? saved.map(Number).filter(Number.isFinite) : []
    } catch {
      return []
    }
  })
  const trackRef = useRef<HTMLDivElement>(null)

  const loadManifest = useCallback(() => {
    setLoading(true)
    setError('')
    setManifest(undefined)
    setTime(0)
    getRecordingPreviewManifest(recording.id)
      .then(next => setManifest(next))
      .catch((reason: any) => {
        const detail = reason?.response?.data?.detail
        setError(
          typeof detail === 'string'
            ? detail
            : detail?.message || '无法生成视频时间轴预览',
        )
      })
      .finally(() => setLoading(false))
  }, [recording.id])

  useEffect(() => {
    loadManifest()
  }, [loadManifest])

  useEffect(() => {
    if (!manifest || !playing) return undefined
    const startedAt = performance.now()
    const startedTime = time
    const timer = window.setInterval(() => {
      const next = Math.min(
        manifest.duration_sec,
        startedTime + (performance.now() - startedAt) / 1000 * speed,
      )
      setTime(next)
      if (next >= manifest.duration_sec) setPlaying(false)
    }, 120)
    return () => window.clearInterval(timer)
  }, [manifest, playing, speed])

  useEffect(() => {
    const parsed = parseSegments(value)
    setSegments(parsed)
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey) || 'null')
      setCuts(Array.isArray(saved)
        ? saved.map(Number).filter(Number.isFinite)
        : parsed.flatMap(item => [item.startSec, item.endSec]))
    } catch {
      setCuts(parsed.flatMap(item => [item.startSec, item.endSec]))
    }
  }, [recording.id])

  const duration = manifest?.duration_sec || recording.media_info.duration_sec || 1
  const timelineSamples = manifest?.samples || []
  const candidateMarkers = useMemo(
    () => manifest?.candidates || [],
    [manifest],
  )
  const frameUrl = `/api/v1/preprocessing/recordings/${recording.id}/frame?time_sec=${time.toFixed(3)}`

  const changeCuts = (nextCuts: number[]) => {
    const normalized = Array.from(new Set(nextCuts.map(item => (
      Math.max(0, Math.min(duration, Math.round(item * 1000) / 1000))
    )))).sort((left, right) => left - right)
    setCuts(normalized)
    localStorage.setItem(storageKey, JSON.stringify(normalized))
    const nextSegments = []
    for (let index = 0; index + 1 < normalized.length; index += 2) {
      if (normalized[index + 1] - normalized[index] >= 0.5) {
        nextSegments.push({
          label: `T${String(index / 2 + 1).padStart(2, '0')}`,
          startSec: normalized[index],
          endSec: normalized[index + 1],
        })
      }
    }
    setSegments(nextSegments)
    onChange(serializeSegments(nextSegments))
  }

  const addCut = (candidate?: PreviewCandidate | number) => {
    const nextTime = typeof candidate === 'number' ? candidate : candidate?.time_sec ?? time
    changeCuts([...cuts, nextTime])
  }

  const dragCut = (index: number, event: React.PointerEvent) => {
    const box = trackRef.current?.getBoundingClientRect()
    if (!box) return
    const move = (moveEvent: PointerEvent) => {
      const nextTime = (moveEvent.clientX - box.left) / box.width * duration
      const next = [...cuts]
      next[index] = nextTime
      changeCuts(next)
    }
    const stop = () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', stop)
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', stop)
    event.currentTarget.setPointerCapture?.(event.pointerId)
  }

  const locate = (event: React.MouseEvent<HTMLDivElement>) => {
    if ((event.target as HTMLElement).closest('[data-cut-marker]')) return
    const box = trackRef.current?.getBoundingClientRect()
    if (!box) return
    setTime(Math.max(0, Math.min(duration, (event.clientX - box.left) / box.width * duration)))
  }

  const brightnessPoints = timelineSamples.map((sample, index) => {
    const max = Math.max(...timelineSamples.map(item => item.brightness), 1)
    const min = Math.min(...timelineSamples.map(item => item.brightness), 0)
    const y = 94 - ((sample.brightness - min) / Math.max(max - min, 1)) * 72
    return `${(index / Math.max(timelineSamples.length - 1, 1)) * 100},${y}`
  }).join(' ')
  const motionPoints = timelineSamples.map((sample, index) => {
    const max = Math.max(...timelineSamples.map(item => item.motion), 1)
    const y = 94 - (sample.motion / max) * 72
    return `${(index / Math.max(timelineSamples.length - 1, 1)) * 100},${y}`
  }).join(' ')
  const invalidSegments = segments.filter((item, index) => (
    item.startSec < 0
    || item.endSec > duration
    || item.endSec <= item.startSec
    || (index > 0 && item.startSec < segments[index - 1].endSec)
  ))

  return (
    <Card
      size="small"
      title="时间轴预览与切点定位"
      extra={<Text type="secondary">技术切段不自动命名实验阶段</Text>}
      style={{ marginTop: 14 }}
    >
      {loading && <Spin tip="正在分析亮度与运动变化" />}
      {error && (
        <Alert
          type="warning"
          showIcon
          message={`时间轴辅助预览不可用：${error}`}
          description={(
            <Space direction="vertical" size={6}>
              <Text>
                这不会阻止预处理。仍可在下方手工填写技术时间段，或只执行空间切分。
              </Text>
              <Button
                size="small"
                icon={<ReloadOutlined />}
                loading={loading}
                onClick={loadManifest}
              >
                重试生成时间轴
              </Button>
            </Space>
          )}
        />
      )}
      {manifest && (
        <>
          <div className="preprocess-preview-stage">
            <img src={frameUrl} alt="原始视频时间轴预览帧" />
            <div className="preprocess-preview-overlay">
              <Space wrap>
                <Button
                  type="primary"
                  icon={playing ? <PauseOutlined /> : <PlayCircleOutlined />}
                  onClick={() => setPlaying(current => !current)}
                >
                  {playing ? '暂停' : '播放'}
                </Button>
                <Button onClick={() => setTime(Math.max(0, time - 1 / manifest.fps))}>前一帧</Button>
                <Button onClick={() => setTime(Math.min(duration, time + 1 / manifest.fps))}>后一帧</Button>
                <Tag color="cyan">{formatTime(time)} / {formatTime(duration)}</Tag>
                <Button onClick={() => setSpeed(0.5)}>0.5×</Button>
                <Button onClick={() => setSpeed(1)}>1×</Button>
                <Button onClick={() => setSpeed(4)}>4×</Button>
              </Space>
            </div>
          </div>
          <div
            ref={trackRef}
            className="preprocess-timeline"
            onClick={locate}
            role="slider"
            aria-label="视频切点时间轴"
            aria-valuemin={0}
            aria-valuemax={duration}
            aria-valuenow={time}
            tabIndex={0}
          >
            <svg viewBox="0 0 100 100" preserveAspectRatio="none">
              <polyline points={brightnessPoints} className="preview-brightness-line" />
              <polyline points={motionPoints} className="preview-motion-line" />
            </svg>
            <div
              className="preprocess-playhead"
              style={{ left: `${time / duration * 100}%` }}
            />
            {candidateMarkers.map((candidate, index) => (
              <button
                type="button"
                key={`candidate-${candidate.time_sec}-${index}`}
                className="preprocess-candidate-marker"
                style={{ left: `${candidate.time_sec / duration * 100}%` }}
                title={`${candidate.reason} · ${formatTime(candidate.time_sec)}`}
                onClick={event => {
                  event.stopPropagation()
                  setTime(candidate.time_sec)
                }}
              />
            ))}
            {cuts.map((cut, index) => (
              <button
                type="button"
                data-cut-marker
                key={`cut-${index}-${cut}`}
                className="preprocess-cut-marker"
                style={{ left: `${cut / duration * 100}%` }}
                title={`T${index + 1} · ${formatTime(cut)}（拖动微调）`}
                onPointerDown={event => dragCut(index, event)}
                onClick={event => event.stopPropagation()}
              />
            ))}
          </div>
          <Space wrap style={{ marginTop: 10 }}>
            <Button icon={<PlusOutlined />} onClick={() => addCut()}>
              在当前位置添加切点
            </Button>
            <Button onClick={() => candidateMarkers.forEach(item => addCut(item))}>
              采用全部候选切点
            </Button>
            <Button danger icon={<DeleteOutlined />} onClick={() => changeCuts([])}>
              清空切点
            </Button>
            <Text type="secondary">
              黄色线：亮度；蓝色线：运动；橙色标记：系统候选；绿色标记：用户切点。
            </Text>
          </Space>
          {!!candidateMarkers.length && (
            <Space wrap style={{ marginTop: 10 }}>
              {candidateMarkers.map((candidate, index) => (
                <Button
                  key={`${candidate.time_sec}-${index}`}
                  size="small"
                  onClick={() => {
                    setTime(candidate.time_sec)
                    addCut(candidate)
                  }}
                >
                  {formatTime(candidate.time_sec)} · {candidate.reason}
                </Button>
              ))}
            </Space>
          )}
          <Space direction="vertical" style={{ width: '100%', marginTop: 14 }}>
            {segments.map((segment, index) => (
              <Space key={`${segment.startSec}-${segment.endSec}`} wrap>
                <Tag color="green">{segment.label}</Tag>
                <InputNumber
                  aria-label={`${segment.label}开始秒`}
                  min={0}
                  max={duration}
                  step={0.001}
                  value={segment.startSec}
                  onChange={value => {
                    const next = [...segments]
                    next[index] = { ...next[index], startSec: Number(value || 0) }
                    changeCuts(next.flatMap(item => [item.startSec, item.endSec]))
                  }}
                />
                <Text>至</Text>
                <InputNumber
                  aria-label={`${segment.label}结束秒`}
                  min={0}
                  max={duration}
                  step={0.001}
                  value={segment.endSec}
                  onChange={value => {
                    const next = [...segments]
                    next[index] = { ...next[index], endSec: Number(value || 0) }
                    changeCuts(next.flatMap(item => [item.startSec, item.endSec]))
                  }}
                />
              </Space>
            ))}
          </Space>
          {invalidSegments.length > 0 && (
            <Alert
              type="error"
              showIcon
              style={{ marginTop: 10 }}
              message="时间段存在重叠或无效范围"
              description="请拖动切点或直接修改开始/结束秒数后再执行预处理。"
            />
          )}
          {!segments.length && (
            <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="尚未确认技术时间段；可点击候选或在时间轴上添加切点" />
          )}
        </>
      )}
    </Card>
  )
}
