import { useEffect, useRef, useState } from 'react'
import { Button, Space, Tag, Typography } from 'antd'

export type CircleMask = {
  shape: 'circle'
  coordinate_space: 'normalized'
  center: { x: number; y: number }
  radius: number
  margin_px: number
}

export type EllipseMask = {
  shape: 'ellipse'
  coordinate_space: 'normalized'
  center: { x: number; y: number }
  radius_x: number
  radius_y: number
  margin_px: number
}

export type PolygonMask = {
  shape: 'polygon'
  coordinate_space: 'normalized'
  points: Array<{ x: number; y: number }>
  margin_px: number
}

export type ActivityMask = CircleMask | EllipseMask | PolygonMask

interface MaskEditorProps {
  recordingId: number
  width: number
  height: number
  value: ActivityMask
  onChange: (value: ActivityMask) => void
}

type CanvasPoint = { x: number; y: number }
type DragState =
  | { kind: 'polygon-point'; index: number }
  | { kind: 'circle-center' }
  | { kind: 'circle-radius' }
  | { kind: 'ellipse-center' }
  | { kind: 'ellipse-left' }
  | { kind: 'ellipse-right' }
  | { kind: 'ellipse-top' }
  | { kind: 'ellipse-bottom' }
  | { kind: 'pan'; last: CanvasPoint }
  | null

const clamp = (value: number) => Math.max(0, Math.min(1, value))
const clampZoom = (value: number) => Math.max(1, Math.min(4, value))

export default function MaskEditor({
  recordingId,
  width,
  height,
  value,
  onChange,
}: MaskEditorProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const imageRef = useRef<HTMLImageElement>()
  const [dragState, setDragState] = useState<DragState>(null)
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState<CanvasPoint>({ x: 0, y: 0 })
  const [panMode, setPanMode] = useState(false)
  const [polygonClosed, setPolygonClosed] = useState(
    value.shape === 'polygon' && value.points.length >= 3,
  )

  const sourceToCanvas = (point: CanvasPoint): CanvasPoint => ({
    x: width / 2 + pan.x + (point.x - width / 2) * zoom,
    y: height / 2 + pan.y + (point.y - height / 2) * zoom,
  })

  const canvasToSource = (point: CanvasPoint): CanvasPoint => ({
    x: (point.x - width / 2 - pan.x) / zoom + width / 2,
    y: (point.y - height / 2 - pan.y) / zoom + height / 2,
  })

  const eventCanvasPoint = (
    event: React.PointerEvent<HTMLCanvasElement>
      | React.WheelEvent<HTMLCanvasElement>,
  ): CanvasPoint => {
    const rect = event.currentTarget.getBoundingClientRect()
    return {
      x: (event.clientX - rect.left) / rect.width * width,
      y: (event.clientY - rect.top) / rect.height * height,
    }
  }

  const normalizedPoint = (
    event: React.PointerEvent<HTMLCanvasElement>,
  ) => {
    const source = canvasToSource(eventCanvasPoint(event))
    return {
      x: clamp(source.x / width),
      y: clamp(source.y / height),
    }
  }

  const draw = () => {
    const canvas = canvasRef.current
    const image = imageRef.current
    if (!canvas || !image) return
    const context = canvas.getContext('2d')
    if (!context) return
    context.clearRect(0, 0, width, height)
    context.fillStyle = '#16272d'
    context.fillRect(0, 0, width, height)

    context.save()
    context.translate(width / 2 + pan.x, height / 2 + pan.y)
    context.scale(zoom, zoom)
    context.translate(-width / 2, -height / 2)
    context.drawImage(image, 0, 0, width, height)

    context.fillStyle = 'rgba(20, 184, 166, 0.25)'
    context.strokeStyle = '#19c6b3'
    context.lineWidth = Math.max(2, width / 400) / zoom
    const handleRadius = Math.max(6, width / 180) / zoom
    if (value.shape === 'circle') {
      const cx = value.center.x * width
      const cy = value.center.y * height
      const radius = value.radius * Math.min(width, height)
      context.beginPath()
      context.arc(cx, cy, radius, 0, Math.PI * 2)
      context.fill()
      context.stroke()

      for (const point of [
        { x: cx, y: cy },
        { x: cx + radius, y: cy },
      ]) {
        context.beginPath()
        context.arc(point.x, point.y, handleRadius, 0, Math.PI * 2)
        context.fillStyle = '#ffffff'
        context.fill()
        context.stroke()
      }
    } else if (value.shape === 'ellipse') {
      const cx = value.center.x * width
      const cy = value.center.y * height
      const radiusX = value.radius_x * width
      const radiusY = value.radius_y * height
      context.beginPath()
      context.ellipse(cx, cy, radiusX, radiusY, 0, 0, Math.PI * 2)
      context.fill()
      context.stroke()

      for (const point of [
        { x: cx, y: cy },
        { x: cx + radiusX, y: cy },
        { x: cx - radiusX, y: cy },
        { x: cx, y: cy + radiusY },
        { x: cx, y: cy - radiusY },
      ]) {
        context.beginPath()
        context.arc(point.x, point.y, handleRadius, 0, Math.PI * 2)
        context.fillStyle = '#ffffff'
        context.fill()
        context.stroke()
      }
    } else if (value.points.length) {
      context.beginPath()
      value.points.forEach((point, index) => {
        const x = point.x * width
        const y = point.y * height
        if (index === 0) context.moveTo(x, y)
        else context.lineTo(x, y)
      })
      if (value.points.length >= 3) {
        context.closePath()
        context.fill()
      }
      context.stroke()
      value.points.forEach((point, index) => {
        context.beginPath()
        context.arc(
          point.x * width,
          point.y * height,
          handleRadius,
          0,
          Math.PI * 2,
        )
        context.fillStyle = (
          dragState?.kind === 'polygon-point' && dragState.index === index
            ? '#ffd666' : '#ffffff'
        )
        context.fill()
        context.stroke()
      })
    }
    context.restore()
  }

  useEffect(() => {
    const image = new Image()
    image.onload = () => {
      imageRef.current = image
      draw()
    }
    image.src = `/api/v1/preprocessing/recordings/${recordingId}/preview-frame`
  }, [recordingId, width, height])

  useEffect(draw, [value, width, height, zoom, pan, dragState])

  useEffect(() => {
    setZoom(1)
    setPan({ x: 0, y: 0 })
    setPanMode(false)
    setPolygonClosed(value.shape === 'polygon' && value.points.length >= 3)
  }, [recordingId, value.shape])

  const hitRadiusInCanvas = (
    event: React.PointerEvent<HTMLCanvasElement>,
  ) => {
    const rect = event.currentTarget.getBoundingClientRect()
    return 13 * width / Math.max(rect.width, 1)
  }

  const distance = (left: CanvasPoint, right: CanvasPoint) =>
    Math.hypot(left.x - right.x, left.y - right.y)

  const pointerDown = (event: React.PointerEvent<HTMLCanvasElement>) => {
    const canvasPoint = eventCanvasPoint(event)
    event.currentTarget.setPointerCapture(event.pointerId)
    if (panMode) {
      setDragState({ kind: 'pan', last: canvasPoint })
      return
    }

    const hitRadius = hitRadiusInCanvas(event)
    if (value.shape === 'polygon') {
      const hitIndex = value.points.findIndex(point => (
        distance(
          sourceToCanvas({ x: point.x * width, y: point.y * height }),
          canvasPoint,
        ) <= hitRadius
      ))
      if (hitIndex >= 0) {
        setDragState({ kind: 'polygon-point', index: hitIndex })
      } else if (!polygonClosed) {
        onChange({ ...value, points: [...value.points, normalizedPoint(event)] })
      }
      return
    }

    const centerSource = {
      x: value.center.x * width,
      y: value.center.y * height,
    }
    if (value.shape === 'ellipse') {
      const centerCanvas = sourceToCanvas(centerSource)
      const edgeXCanvas = sourceToCanvas({
        x: centerSource.x + value.radius_x * width,
        y: centerSource.y,
      })
      const oppositeEdgeXCanvas = sourceToCanvas({
        x: centerSource.x - value.radius_x * width,
        y: centerSource.y,
      })
      const edgeYCanvas = sourceToCanvas({
        x: centerSource.x,
        y: centerSource.y + value.radius_y * height,
      })
      const oppositeEdgeYCanvas = sourceToCanvas({
        x: centerSource.x,
        y: centerSource.y - value.radius_y * height,
      })
      if (distance(centerCanvas, canvasPoint) <= hitRadius) {
        setDragState({ kind: 'ellipse-center' })
      } else if (distance(edgeXCanvas, canvasPoint) <= hitRadius * 1.3) {
        setDragState({ kind: 'ellipse-right' })
      } else if (distance(oppositeEdgeXCanvas, canvasPoint) <= hitRadius * 1.3) {
        setDragState({ kind: 'ellipse-left' })
      } else if (distance(edgeYCanvas, canvasPoint) <= hitRadius * 1.3) {
        setDragState({ kind: 'ellipse-bottom' })
      } else if (distance(oppositeEdgeYCanvas, canvasPoint) <= hitRadius * 1.3) {
        setDragState({ kind: 'ellipse-top' })
      } else {
        const point = normalizedPoint(event)
        onChange({
          ...value,
          center: point,
          radius_x: 0.01,
          radius_y: 0.01,
        })
        setDragState({ kind: 'ellipse-right' })
      }
      return
    }
    const radiusPixels = value.radius * Math.min(width, height)
    const centerCanvas = sourceToCanvas(centerSource)
    const edgeCanvas = sourceToCanvas({
      x: centerSource.x + radiusPixels,
      y: centerSource.y,
    })
    if (distance(centerCanvas, canvasPoint) <= hitRadius) {
      setDragState({ kind: 'circle-center' })
    } else if (distance(edgeCanvas, canvasPoint) <= hitRadius * 1.3) {
      setDragState({ kind: 'circle-radius' })
    } else {
      const point = normalizedPoint(event)
      onChange({ ...value, center: point, radius: 0.01 })
      setDragState({ kind: 'circle-radius' })
    }
  }

  const pointerMove = (event: React.PointerEvent<HTMLCanvasElement>) => {
    if (!dragState) return
    if (dragState.kind === 'pan') {
      const current = eventCanvasPoint(event)
      setPan(previous => ({
        x: previous.x + current.x - dragState.last.x,
        y: previous.y + current.y - dragState.last.y,
      }))
      setDragState({ kind: 'pan', last: current })
      return
    }
    const point = normalizedPoint(event)
    if (value.shape === 'polygon' && dragState.kind === 'polygon-point') {
      const points = [...value.points]
      points[dragState.index] = point
      onChange({ ...value, points })
      return
    }
    if (value.shape === 'ellipse') {
      if (dragState.kind === 'ellipse-center') {
        onChange({ ...value, center: point })
      } else if (dragState.kind === 'ellipse-left') {
        const right = value.center.x + value.radius_x
        const left = Math.min(right - 0.01, point.x)
        onChange({
          ...value,
          center: { ...value.center, x: (left + right) / 2 },
          radius_x: Math.max(0.005, (right - left) / 2),
        })
      } else if (dragState.kind === 'ellipse-right') {
        const left = value.center.x - value.radius_x
        const right = Math.max(left + 0.01, point.x)
        onChange({
          ...value,
          center: { ...value.center, x: (left + right) / 2 },
          radius_x: Math.max(0.005, (right - left) / 2),
        })
      } else if (dragState.kind === 'ellipse-top') {
        const bottom = value.center.y + value.radius_y
        const top = Math.min(bottom - 0.01, point.y)
        onChange({
          ...value,
          center: { ...value.center, y: (top + bottom) / 2 },
          radius_y: Math.max(0.005, (bottom - top) / 2),
        })
      } else if (dragState.kind === 'ellipse-bottom') {
        const top = value.center.y - value.radius_y
        const bottom = Math.max(top + 0.01, point.y)
        onChange({
          ...value,
          center: { ...value.center, y: (top + bottom) / 2 },
          radius_y: Math.max(0.005, (bottom - top) / 2),
        })
      }
      return
    }
    if (value.shape !== 'circle') return
    if (dragState.kind === 'circle-center') {
      onChange({ ...value, center: point })
    } else if (dragState.kind === 'circle-radius') {
      const dx = (point.x - value.center.x) * width
      const dy = (point.y - value.center.y) * height
      onChange({
        ...value,
        radius: Math.max(
          0.01,
          Math.sqrt(dx * dx + dy * dy) / Math.min(width, height),
        ),
      })
    }
  }

  const finishDrag = (event: React.PointerEvent<HTMLCanvasElement>) => {
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId)
    }
    setDragState(null)
  }

  const applyZoom = (nextZoom: number, anchor?: CanvasPoint) => {
    const next = clampZoom(nextZoom)
    const focus = anchor || { x: width / 2, y: height / 2 }
    const sourceAtFocus = canvasToSource(focus)
    setPan({
      x: focus.x - width / 2 - (sourceAtFocus.x - width / 2) * next,
      y: focus.y - height / 2 - (sourceAtFocus.y - height / 2) * next,
    })
    setZoom(next)
  }

  const wheel = (event: React.WheelEvent<HTMLCanvasElement>) => {
    event.preventDefault()
    applyZoom(
      zoom * (event.deltaY < 0 ? 1.18 : 1 / 1.18),
      eventCanvasPoint(event),
    )
  }

  const resetView = () => {
    setZoom(1)
    setPan({ x: 0, y: 0 })
    setPanMode(false)
  }

  const resetMask = () => {
    setPolygonClosed(false)
    if (value.shape === 'circle') {
      onChange({
        shape: 'circle',
        coordinate_space: 'normalized',
        center: { x: 0.5, y: 0.5 },
        radius: 0.4,
        margin_px: 0,
      })
    } else if (value.shape === 'ellipse') {
      onChange({
        shape: 'ellipse',
        coordinate_space: 'normalized',
        center: { x: 0.5, y: 0.5 },
        radius_x: 0.4,
        radius_y: 0.34,
        margin_px: 0,
      })
    } else {
      onChange({ ...value, points: [] })
    }
  }

  return (
    <div className="mask-editor">
      <Space wrap style={{ marginBottom: 8 }}>
        <Button
          size="small"
          aria-label="缩小掩膜画面"
          disabled={zoom <= 1}
          onClick={() => applyZoom(zoom / 1.25)}
        >
          − 缩小
        </Button>
        <Button
          size="small"
          aria-label="放大掩膜画面"
          disabled={zoom >= 4}
          onClick={() => applyZoom(zoom * 1.25)}
        >
          ＋ 放大
        </Button>
        <Tag color="blue">{Math.round(zoom * 100)}%</Tag>
        <Button
          size="small"
          type={panMode ? 'primary' : 'default'}
          disabled={zoom <= 1}
          onClick={() => setPanMode(current => !current)}
        >
          {panMode ? '结束平移' : '平移画面'}
        </Button>
        <Button size="small" disabled={zoom === 1 && !pan.x && !pan.y} onClick={resetView}>
          重置视图
        </Button>
      </Space>
      <canvas
        ref={canvasRef}
        width={width}
        height={height}
        aria-label="活动区域掩膜编辑器"
        style={{
          cursor: panMode
            ? (dragState?.kind === 'pan' ? 'grabbing' : 'grab')
            : 'crosshair',
        }}
        onPointerDown={pointerDown}
        onPointerMove={pointerMove}
        onPointerUp={finishDrag}
        onPointerCancel={finishDrag}
        onWheel={wheel}
      />
      <Space wrap style={{ marginTop: 8 }}>
        {value.shape === 'polygon' && (
          <>
            <Button
              size="small"
              disabled={!value.points.length || polygonClosed}
              onClick={() => onChange({
                ...value,
                points: value.points.slice(0, -1),
              })}
            >
              撤销一个点
            </Button>
            <Button
              size="small"
              type={polygonClosed ? 'default' : 'primary'}
              disabled={value.points.length < 3}
              onClick={() => setPolygonClosed(current => !current)}
            >
              {polygonClosed ? '继续添加点' : '完成轮廓'}
            </Button>
          </>
        )}
        <Button size="small" onClick={resetMask}>重新绘制</Button>
        <Typography.Text type="secondary">
          {panMode
            ? '拖动画面查看细节；滚轮也可缩放'
            : value.shape === 'circle'
              ? '拖动圆心移动，拖动右侧控制点调整半径'
              : value.shape === 'ellipse'
                ? '四个边界点可独立贴边；拖动一侧时对侧保持固定'
              : polygonClosed
                ? `轮廓已固定；可直接拖动 ${value.points.length} 个控制点微调`
                : `沿边缘点击加点，当前 ${value.points.length} 个点`}
        </Typography.Text>
      </Space>
    </div>
  )
}
