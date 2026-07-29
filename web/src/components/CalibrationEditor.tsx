import { useEffect, useMemo, useRef, useState } from 'react'
import type {
  PointerEvent as ReactPointerEvent, WheelEvent as ReactWheelEvent,
} from 'react'
import { Alert, Button, InputNumber, Select, Space, Spin, Typography } from 'antd'
import {
  DragOutlined, MinusOutlined, PlusOutlined, ReloadOutlined,
} from '@ant-design/icons'

type CalibrationConfig = Record<string, any>
type ShapeKind = 'rect' | 'circle' | 'ellipse'
type ShapeItem = {
  path: Array<string | number>
  key: string
  label: string
  kind: ShapeKind
  value: Record<string, number>
  color: string
}
type DragState = {
  item: ShapeItem
  mode:
    | 'move' | 'nw' | 'ne' | 'sw' | 'se' | 'radius'
    | 'ellipse-left' | 'ellipse-right' | 'ellipse-top' | 'ellipse-bottom'
  startX: number
  startY: number
}
type Viewport = { x: number; y: number; width: number; height: number }
type PanState = { clientX: number; clientY: number; viewport: Viewport }
type ScaleDragState = {
  mode: 'draw' | 'start' | 'end'
  start: { x: number; y: number }
  original: Record<string, number>
}

const COLORS = ['#13c2c2', '#1677ff', '#722ed1', '#eb2f96', '#fa8c16', '#52c41a']
const LABELS: Record<string, string> = {
  arena: '实验区域',
  old_object: '熟悉物体',
  new_object: '新物体',
  open_arms: '开放臂',
  close_arms: '闭合臂',
  left_rect: '左箱',
  right_rect: '右箱',
  left_zone: '左侧互动区',
  right_zone: '右侧互动区',
}
LABELS.tracking_exclusions = '刺激笼核心参考区'

function isRect(value: any) {
  return value && ['x1', 'y1', 'x2', 'y2'].every(key => Number.isFinite(Number(value[key])))
}

function isCircle(value: any) {
  return value
    && Number.isFinite(Number(value.cx))
    && Number.isFinite(Number(value.cy))
    && Number.isFinite(Number(value.r ?? value.radius))
}

function isEllipse(value: any) {
  return value
    && Number.isFinite(Number(value.cx))
    && Number.isFinite(Number(value.cy))
    && Number.isFinite(Number(value.rx))
    && Number.isFinite(Number(value.ry))
}

function collectShapes(config: CalibrationConfig): ShapeItem[] {
  const items: ShapeItem[] = []
  let colorIndex = 0
  Object.entries(config).forEach(([key, value]) => {
    if (key === '_canvas' || key === 'scale_line' || key === 'tracking_exclusions') return
    const add = (candidate: any, path: Array<string | number>, suffix = '') => {
      const kind = isRect(candidate)
        ? 'rect'
        : isEllipse(candidate)
          ? 'ellipse'
          : isCircle(candidate)
            ? 'circle'
            : null
      if (!kind) return
      items.push({
        path,
        key,
        label: `${LABELS[key] || key}${suffix}`,
        kind,
        value: candidate,
        color: key === 'tracking_exclusions'
          ? '#ff4d4f'
          : COLORS[colorIndex % COLORS.length],
      })
      colorIndex += 1
    }
    if (Array.isArray(value)) {
      value.forEach((candidate, index) => add(candidate, [key, index], ` ${index + 1}`))
    } else {
      add(value, [key])
    }
  })
  return items
}

function getAtPath(config: CalibrationConfig, path: Array<string | number>) {
  return path.reduce((current, key) => current[key], config as any)
}

function setAtPath(
  config: CalibrationConfig,
  path: Array<string | number>,
  value: Record<string, number>,
) {
  const next = structuredClone(config)
  let parent: any = next
  path.slice(0, -1).forEach(key => { parent = parent[key] })
  parent[path[path.length - 1]] = value
  return next
}

function scaleConfig(
  config: CalibrationConfig,
  width: number,
  height: number,
  referenceWidth: number,
  referenceHeight: number,
) {
  const sourceWidth = Number(config._canvas?.width || referenceWidth)
  const sourceHeight = Number(config._canvas?.height || referenceHeight)
  if (sourceWidth === width && sourceHeight === height) {
    return { ...config, _canvas: { width, height } }
  }
  const sx = width / sourceWidth
  const sy = height / sourceHeight
  const next = structuredClone(config)
  collectShapes(next).forEach(item => {
    const value = getAtPath(next, item.path)
    if (item.kind === 'rect') {
      Object.assign(value, {
        x1: value.x1 * sx,
        y1: value.y1 * sy,
        x2: value.x2 * sx,
        y2: value.y2 * sy,
      })
    } else if (item.kind === 'ellipse') {
      Object.assign(value, {
        cx: value.cx * sx,
        cy: value.cy * sy,
        rx: value.rx * sx,
        ry: value.ry * sy,
      })
      if (Number.isFinite(Number(value.radius))) {
        value.radius *= (sx + sy) / 2
      }
    } else {
      const radiusKey = value.r == null ? 'radius' : 'r'
      Object.assign(value, {
        cx: value.cx * sx,
        cy: value.cy * sy,
        [radiusKey]: value[radiusKey] * ((sx + sy) / 2),
      })
    }
  })
  if (next.scale_line) {
    next.scale_line = {
      ...next.scale_line,
      x1: Number(next.scale_line.x1) * sx,
      y1: Number(next.scale_line.y1) * sy,
      x2: Number(next.scale_line.x2) * sx,
      y2: Number(next.scale_line.y2) * sy,
    }
  }
  next._canvas = { width, height }
  return next
}

export default function CalibrationEditor({
  experimentId,
  paradigm,
  value,
  systemDefault,
  onChange,
  mode = 'regions',
}: {
  experimentId: number
  paradigm: string
  value: CalibrationConfig
  systemDefault: CalibrationConfig
  onChange: (next: CalibrationConfig) => void
  mode?: 'regions' | 'scale'
}) {
  const svgRef = useRef<SVGSVGElement>(null)
  const dragRef = useRef<DragState>()
  const panRef = useRef<PanState>()
  const scaleDragRef = useRef<ScaleDragState>()
  const [size, setSize] = useState({ width: 1000, height: 1000 })
  const [viewport, setViewport] = useState<Viewport>({
    x: 0, y: 0, width: 1000, height: 1000,
  })
  const [panMode, setPanMode] = useState(false)
  const [frameUrl, setFrameUrl] = useState('')
  const [imageError, setImageError] = useState('')
  const shapes = useMemo(() => collectShapes(value), [value])

  useEffect(() => {
    setPanMode(false)
    panRef.current = undefined
  }, [mode])

  useEffect(() => {
    const controller = new AbortController()
    setFrameUrl('')
    setImageError('')
    fetch(`/api/v1/workflows/experiments/${experimentId}/calibration-frame`, {
      signal: controller.signal,
    })
      .then(async response => {
        if (!response.ok) {
          const payload = await response.json().catch(() => ({}))
          const detail = payload?.detail
          if (response.status === 404 && detail === 'Not Found') {
            throw new Error('当前后台服务版本过旧，请退出并重新启动 BehaviorApp。')
          }
          throw new Error(
            typeof detail === 'string' ? detail : '没有找到可用于标定的视频帧',
          )
        }
        return response.blob()
      })
      .then(blob => {
        const reader = new FileReader()
        reader.onload = () => {
          if (controller.signal.aborted || typeof reader.result !== 'string') return
          const dataUrl = reader.result
          const probe = new Image()
          probe.onload = () => {
            if (controller.signal.aborted) return
            const nextSize = {
              width: probe.naturalWidth || 1000,
              height: probe.naturalHeight || 1000,
            }
            setSize(nextSize)
            setViewport({ x: 0, y: 0, ...nextSize })
            setImageError('')
            setFrameUrl(dataUrl)
          }
          probe.onerror = () => setImageError('标定背景帧不是有效图像')
          probe.src = dataUrl
        }
        reader.onerror = () => setImageError('无法读取标定背景帧数据')
        reader.readAsDataURL(blob)
      })
      .catch(error => {
        if (error?.name !== 'AbortError') {
          setImageError(error?.message || '无法读取标定背景帧')
        }
      })
    return () => {
      controller.abort()
    }
  }, [experimentId])

  useEffect(() => {
    if (!size.width || !size.height) return
    const reference = paradigm === '3CT'
      ? { width: 900, height: 600 }
      : { width: 1000, height: 1000 }
    if (
      Number(value._canvas?.width) === size.width
      && Number(value._canvas?.height) === size.height
    ) return
    onChange(scaleConfig(
      value,
      size.width,
      size.height,
      reference.width,
      reference.height,
    ))
  }, [size.width, size.height])

  const point = (event: ReactPointerEvent) => {
    const svg = svgRef.current!
    const matrix = svg.getScreenCTM()
    if (!matrix) return { x: 0, y: 0 }
    const cursor = new DOMPoint(event.clientX, event.clientY)
      .matrixTransform(matrix.inverse())
    return { x: cursor.x, y: cursor.y }
  }

  const clampViewport = (next: Viewport) => {
    const width = Math.max(size.width / 8, Math.min(size.width, next.width))
    const height = width * size.height / size.width
    return {
      width,
      height,
      x: Math.max(0, Math.min(size.width - width, next.x)),
      y: Math.max(0, Math.min(size.height - height, next.y)),
    }
  }

  const zoomAt = (factor: number, center = {
    x: viewport.x + viewport.width / 2,
    y: viewport.y + viewport.height / 2,
  }) => {
    setViewport(current => clampViewport({
      width: current.width * factor,
      height: current.height * factor,
      x: center.x - (center.x - current.x) * factor,
      y: center.y - (center.y - current.y) * factor,
    }))
  }

  const startPan = (event: ReactPointerEvent) => {
    event.preventDefault()
    panRef.current = {
      clientX: event.clientX,
      clientY: event.clientY,
      viewport: { ...viewport },
    }
    svgRef.current?.setPointerCapture(event.pointerId)
  }

  const updateScale = (line: Record<string, number>) => {
    const pixelLength = Math.hypot(line.x2 - line.x1, line.y2 - line.y1)
    const realLength = Number(line.real_length_cm || value.scale_line?.real_length_cm || 10)
    onChange({
      ...value,
      scale_line: { ...line, real_length_cm: realLength },
      pixel2cm: pixelLength > 0 ? realLength / pixelLength : Number(value.pixel2cm || 0.05),
    })
  }

  const startScale = (
    event: ReactPointerEvent,
    scaleMode: ScaleDragState['mode'] = 'draw',
  ) => {
    event.preventDefault()
    event.stopPropagation()
    const cursor = point(event)
    const original = value.scale_line || {
      x1: cursor.x, y1: cursor.y, x2: cursor.x, y2: cursor.y,
      real_length_cm: 10,
    }
    scaleDragRef.current = { mode: scaleMode, start: cursor, original }
    if (scaleMode === 'draw') updateScale({
      ...original, x1: cursor.x, y1: cursor.y, x2: cursor.x, y2: cursor.y,
    })
    svgRef.current?.setPointerCapture(event.pointerId)
  }

  const startDrag = (
    event: ReactPointerEvent,
    item: ShapeItem,
    mode: DragState['mode'],
  ) => {
    event.preventDefault()
    event.stopPropagation()
    const cursor = point(event)
    dragRef.current = {
      item: { ...item, value: structuredClone(item.value) },
      mode,
      startX: cursor.x,
      startY: cursor.y,
    }
    svgRef.current?.setPointerCapture(event.pointerId)
  }

  const move = (event: ReactPointerEvent) => {
    if (panRef.current) {
      const rect = svgRef.current?.getBoundingClientRect()
      if (!rect) return
      const dx = (event.clientX - panRef.current.clientX)
        * panRef.current.viewport.width / rect.width
      const dy = (event.clientY - panRef.current.clientY)
        * panRef.current.viewport.height / rect.height
      setViewport(clampViewport({
        ...panRef.current.viewport,
        x: panRef.current.viewport.x - dx,
        y: panRef.current.viewport.y - dy,
      }))
      return
    }
    if (scaleDragRef.current) {
      const cursor = point(event)
      const scaleDrag = scaleDragRef.current
      const original = scaleDrag.original
      if (scaleDrag.mode === 'start') {
        updateScale({ ...original, x1: cursor.x, y1: cursor.y })
      } else {
        updateScale({ ...original, x2: cursor.x, y2: cursor.y })
      }
      return
    }
    const drag = dragRef.current
    if (!drag) return
    const cursor = point(event)
    const dx = cursor.x - drag.startX
    const dy = cursor.y - drag.startY
    const original = drag.item.value
    let nextValue: Record<string, number>
    if (drag.item.kind === 'rect') {
      nextValue = { ...original }
      if (drag.mode === 'move') {
        nextValue.x1 += dx; nextValue.x2 += dx
        nextValue.y1 += dy; nextValue.y2 += dy
      } else {
        if (drag.mode.includes('n')) nextValue.y1 = original.y1 + dy
        if (drag.mode.includes('s')) nextValue.y2 = original.y2 + dy
        if (drag.mode.includes('w')) nextValue.x1 = original.x1 + dx
        if (drag.mode.includes('e')) nextValue.x2 = original.x2 + dx
      }
      nextValue.x1 = Math.max(0, Math.min(nextValue.x1, size.width))
      nextValue.x2 = Math.max(0, Math.min(nextValue.x2, size.width))
      nextValue.y1 = Math.max(0, Math.min(nextValue.y1, size.height))
      nextValue.y2 = Math.max(0, Math.min(nextValue.y2, size.height))
    } else if (drag.item.kind === 'ellipse') {
      nextValue = { ...original }
      if (drag.mode === 'move') {
        nextValue.cx = Math.max(0, Math.min(size.width, original.cx + dx))
        nextValue.cy = Math.max(0, Math.min(size.height, original.cy + dy))
      } else if (drag.mode === 'ellipse-left') {
        const right = original.cx + original.rx
        const left = Math.max(0, Math.min(right - 6, cursor.x))
        nextValue.cx = (left + right) / 2
        nextValue.rx = (right - left) / 2
      } else if (drag.mode === 'ellipse-right') {
        const left = original.cx - original.rx
        const right = Math.min(size.width, Math.max(left + 6, cursor.x))
        nextValue.cx = (left + right) / 2
        nextValue.rx = (right - left) / 2
      } else if (drag.mode === 'ellipse-top') {
        const bottom = original.cy + original.ry
        const top = Math.max(0, Math.min(bottom - 6, cursor.y))
        nextValue.cy = (top + bottom) / 2
        nextValue.ry = (bottom - top) / 2
      } else if (drag.mode === 'ellipse-bottom') {
        const top = original.cy - original.ry
        const bottom = Math.min(size.height, Math.max(top + 6, cursor.y))
        nextValue.cy = (top + bottom) / 2
        nextValue.ry = (bottom - top) / 2
      }
    } else {
      const radiusKey = original.r == null ? 'radius' : 'r'
      nextValue = { ...original }
      if (drag.mode === 'move') {
        nextValue.cx = Math.max(0, Math.min(size.width, original.cx + dx))
        nextValue.cy = Math.max(0, Math.min(size.height, original.cy + dy))
      } else {
        nextValue[radiusKey] = Math.max(
          3,
          Math.hypot(cursor.x - original.cx, cursor.y - original.cy),
        )
      }
    }
    onChange(setAtPath(value, drag.item.path, nextValue))
  }

  const stop = (event: ReactPointerEvent) => {
    if (dragRef.current || panRef.current || scaleDragRef.current) {
      svgRef.current?.releasePointerCapture(event.pointerId)
    }
    dragRef.current = undefined
    panRef.current = undefined
    scaleDragRef.current = undefined
  }

  const wheel = (event: ReactWheelEvent) => {
    event.preventDefault()
    zoomAt(event.deltaY > 0 ? 1.2 : 0.8, point(event as unknown as ReactPointerEvent))
  }

  const reset = () => {
    const reference = paradigm === '3CT'
      ? { width: 900, height: 600 }
      : { width: 1000, height: 1000 }
    onChange(scaleConfig(
      systemDefault,
      size.width,
      size.height,
      reference.width,
      reference.height,
    ))
  }

  return (
    <div>
      <Typography.Paragraph type="secondary">
        {mode === 'regions'
          ? '拖动彩色区域调整位置，拖动白色控制点修改大小。滚轮可缩放，启用平移后可拖动画面。'
          : '在图上按住并拖动绘制标尺；也可以拖动标尺两端进行微调。'}
      </Typography.Paragraph>
      {mode === 'regions' && paradigm === '3CT' && (
        <Alert
          type="info"
          showIcon
          message="系统会区分互动区与笼体核心区"
          description="笼体核心不会从视频中抹除。连续进入核心区的被试鼠仍会被追踪，并单独记录为疑似爬笼时间；核心区停留不计入社交探索时间。"
          style={{ marginBottom: 12 }}
        />
      )}
      {mode === 'regions' && paradigm === 'BARNES' && (
        <Alert
          type="info"
          showIcon
          message="青色椭圆是追踪有效区"
          description="拖动中心可移动整个椭圆；四个边界点可独立贴边，拖动一侧时对侧保持固定。椭圆外背景不会参与追踪，调整边界不会改变逃生洞位置。"
          style={{ marginBottom: 12 }}
        />
      )}
      <Space wrap style={{ marginBottom: 12 }}>
        <Button
          aria-label="放大标定画面"
          icon={<PlusOutlined />}
          onClick={() => zoomAt(0.8)}
        >
          放大
        </Button>
        <Button
          aria-label="缩小标定画面"
          icon={<MinusOutlined />}
          onClick={() => zoomAt(1.2)}
        >
          缩小
        </Button>
        <Button
          type={panMode ? 'primary' : 'default'}
          icon={<DragOutlined />}
          onClick={() => setPanMode(current => !current)}
        >
          平移画面
        </Button>
        <Button onClick={() => setViewport({ x: 0, y: 0, ...size })}>
          适合窗口
        </Button>
        <Typography.Text type="secondary">
          {Math.round(size.width / viewport.width * 100)}%
        </Typography.Text>
      </Space>
      {imageError && (
        <Alert
          type="warning"
          showIcon
          message="无法读取标定背景帧"
          description={imageError}
          style={{ marginBottom: 12 }}
        />
      )}
      {!frameUrl && !imageError && (
        <div style={{ marginBottom: 12 }}>
          <Spin size="small" /> <Typography.Text type="secondary">正在读取已分配视频的背景帧</Typography.Text>
        </div>
      )}
      <svg
        ref={svgRef}
        aria-label="装置区域标定编辑器"
        viewBox={`${viewport.x} ${viewport.y} ${viewport.width} ${viewport.height}`}
        onPointerDown={event => {
          if (panMode) startPan(event)
          else if (mode === 'scale') startScale(event)
        }}
        onPointerMove={move}
        onPointerUp={stop}
        onPointerCancel={stop}
        onWheel={wheel}
        style={{
          width: '100%',
          maxHeight: 620,
          aspectRatio: `${size.width} / ${size.height}`,
          background: '#111',
          borderRadius: 8,
          touchAction: 'none',
          userSelect: 'none',
        }}
      >
        {frameUrl && (
          <image
            href={frameUrl}
            x={0}
            y={0}
            width={size.width}
            height={size.height}
            preserveAspectRatio="none"
            onError={() => setImageError('标定背景帧无法显示')}
          />
        )}
        {shapes.map(item => {
          if (item.kind === 'rect') {
            const x1 = Math.min(item.value.x1, item.value.x2)
            const x2 = Math.max(item.value.x1, item.value.x2)
            const y1 = Math.min(item.value.y1, item.value.y2)
            const y2 = Math.max(item.value.y1, item.value.y2)
            const corners: Array<[number, number, DragState['mode']]> = [
              [x1, y1, 'nw'], [x2, y1, 'ne'],
              [x1, y2, 'sw'], [x2, y2, 'se'],
            ]
            return (
              <g key={item.path.join('.')}>
                <rect
                  x={x1} y={y1} width={x2 - x1} height={y2 - y1}
                  fill={item.color} fillOpacity={0.2}
                  stroke={item.color} strokeWidth={Math.max(2, size.width / 350)}
                  pointerEvents={mode === 'regions' && !panMode ? 'all' : 'none'}
                  onPointerDown={event => startDrag(event, item, 'move')}
                />
                <text
                  x={x1 + 6}
                  y={y1 + 18}
                  fill="white"
                  fontSize={14}
                  pointerEvents="none"
                >
                  {item.label}
                </text>
                {corners.map(([x, y, handleMode]) => (
                  <circle
                    key={handleMode}
                    cx={x} cy={y} r={Math.max(5, size.width / 160)}
                    fill="white" stroke={item.color} strokeWidth={2}
                    pointerEvents={mode === 'regions' && !panMode ? 'all' : 'none'}
                    onPointerDown={event => startDrag(event, item, handleMode)}
                  />
                ))}
              </g>
            )
          }
          if (item.kind === 'ellipse') {
            return (
              <g key={item.path.join('.')}>
                <ellipse
                  cx={item.value.cx}
                  cy={item.value.cy}
                  rx={item.value.rx}
                  ry={item.value.ry}
                  fill={item.color}
                  fillOpacity={0.2}
                  stroke={item.color}
                  strokeWidth={Math.max(2, size.width / 350)}
                  pointerEvents={mode === 'regions' && !panMode ? 'all' : 'none'}
                  onPointerDown={event => startDrag(event, item, 'move')}
                />
                <text
                  x={item.value.cx - item.value.rx}
                  y={item.value.cy - item.value.ry - 8}
                  fill="white"
                  fontSize={14}
                  pointerEvents="none"
                >
                  {item.label}
                </text>
                {[
                  [item.value.cx, item.value.cy, 'move'],
                  [item.value.cx + item.value.rx, item.value.cy, 'ellipse-right'],
                  [item.value.cx - item.value.rx, item.value.cy, 'ellipse-left'],
                  [item.value.cx, item.value.cy + item.value.ry, 'ellipse-bottom'],
                  [item.value.cx, item.value.cy - item.value.ry, 'ellipse-top'],
                ].map(([cx, cy, handleMode], handleIndex) => (
                  <circle
                    key={`${String(handleMode)}-${handleIndex}`}
                    cx={Number(cx)}
                    cy={Number(cy)}
                    r={Math.max(5, size.width / 160)}
                    fill="white"
                    stroke={item.color}
                    strokeWidth={2}
                    pointerEvents={mode === 'regions' && !panMode ? 'all' : 'none'}
                    onPointerDown={event => startDrag(
                      event,
                      item,
                      handleMode as DragState['mode'],
                    )}
                  />
                ))}
              </g>
            )
          }
          const radiusKey = item.value.r == null ? 'radius' : 'r'
          const radius = item.value[radiusKey]
          return (
            <g key={item.path.join('.')}>
              <circle
                cx={item.value.cx} cy={item.value.cy} r={radius}
                fill={item.color} fillOpacity={0.2}
                stroke={item.color} strokeWidth={Math.max(2, size.width / 350)}
                pointerEvents={mode === 'regions' && !panMode ? 'all' : 'none'}
                onPointerDown={event => startDrag(event, item, 'move')}
              />
              <text
                x={item.value.cx - radius}
                y={item.value.cy - radius - 8}
                fill="white"
                fontSize={14}
                pointerEvents="none"
              >
                {item.label}
              </text>
              <circle
                cx={item.value.cx} cy={item.value.cy}
                r={Math.max(5, size.width / 160)}
                fill="white" stroke={item.color} strokeWidth={2}
                pointerEvents={mode === 'regions' && !panMode ? 'all' : 'none'}
                onPointerDown={event => startDrag(event, item, 'move')}
              />
              <circle
                cx={item.value.cx + radius} cy={item.value.cy}
                r={Math.max(5, size.width / 160)}
                fill="white" stroke={item.color} strokeWidth={2}
                pointerEvents={mode === 'regions' && !panMode ? 'all' : 'none'}
                onPointerDown={event => startDrag(event, item, 'radius')}
              />
            </g>
          )
        })}
        {mode === 'scale' && !panMode && (
          <rect
            aria-label="比例标尺绘制层"
            x={viewport.x}
            y={viewport.y}
            width={viewport.width}
            height={viewport.height}
            fill="transparent"
            pointerEvents="all"
            onPointerDown={event => startScale(event)}
          />
        )}
        {mode === 'scale' && value.scale_line && (
          <g>
            <line
              x1={value.scale_line.x1}
              y1={value.scale_line.y1}
              x2={value.scale_line.x2}
              y2={value.scale_line.y2}
              stroke="#ff4d4f"
              strokeWidth={Math.max(3, viewport.width / 220)}
              pointerEvents="none"
            />
            {(['start', 'end'] as const).map(endpoint => {
              const isStart = endpoint === 'start'
              return (
                <circle
                  key={endpoint}
                  cx={value.scale_line[isStart ? 'x1' : 'x2']}
                  cy={value.scale_line[isStart ? 'y1' : 'y2']}
                  r={Math.max(6, viewport.width / 100)}
                  fill="white"
                  stroke="#ff4d4f"
                  strokeWidth={2}
                  onPointerDown={event => startScale(event, endpoint)}
                />
              )
            })}
          </g>
        )}
      </svg>
      <Space wrap style={{ marginTop: 12 }}>
        {mode === 'scale' && (
          <>
            <Typography.Text>标尺真实长度</Typography.Text>
            <InputNumber
              aria-label="标尺真实长度"
              min={0.001}
              step={1}
              addonAfter="cm"
              value={Number(value.scale_line?.real_length_cm || 10)}
              onChange={next => updateScale({
                ...(value.scale_line || {
                  x1: size.width * 0.35,
                  y1: size.height * 0.5,
                  x2: size.width * 0.65,
                  y2: size.height * 0.5,
                }),
                real_length_cm: Number(next || 10),
              })}
            />
            <Typography.Text type="secondary">
              标尺像素长度：
              {value.scale_line
                ? Math.hypot(
                  value.scale_line.x2 - value.scale_line.x1,
                  value.scale_line.y2 - value.scale_line.y1,
                ).toFixed(1)
                : '请在图上绘制'}
              ；换算比例：{Number(value.pixel2cm || 0).toFixed(5)} cm/px
            </Typography.Text>
          </>
        )}
        {/* Three-chamber side semantics are selected on the result page and
            recalculate metrics without repeating tracking. */}
        {false && paradigm === '3CT' && (
          <>
            <Typography.Text>社交侧</Typography.Text>
            <Select
              value={value.social_side || 'left'}
              onChange={social_side => onChange({ ...value, social_side })}
              options={[
                { value: 'left', label: '左侧' },
                { value: 'right', label: '右侧' },
              ]}
              style={{ width: 100 }}
            />
          </>
        )}
        <Button icon={<ReloadOutlined />} onClick={reset}>恢复系统推荐区域</Button>
      </Space>
    </div>
  )
}
