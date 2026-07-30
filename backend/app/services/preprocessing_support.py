"""预处理纯媒体算法、技术标识和共享事务上下文。

本模块不拥有 Raw、配方、执行、目录、草稿或正式分配业务用例。
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path, PurePosixPath
import re
from typing import Any, Callable

import cv2
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.preprocessing import RawRecording
from backend.app.schemas.preprocessing import PreprocessOperation
from backend.app.pipeline.file_utils import imread_cn
from backend.app.storage.local import LocalFileStore


@dataclass(slots=True)
class PreprocessingContext:
    """同一预处理用例共享的事务和文件根。"""

    db: AsyncSession
    store: LocalFileStore
    raw_library_root: Path

    @classmethod
    def create(
        cls,
        db: AsyncSession,
        store: LocalFileStore,
        raw_library_root: str | Path | None,
    ) -> "PreprocessingContext":
        root = Path(raw_library_root or "./raw").resolve()
        root.mkdir(parents=True, exist_ok=True)
        return cls(db=db, store=store, raw_library_root=root)


VIDEO_SUFFIXES = {".avi", ".mp4", ".mov", ".mkv", ".wmv", ".m4v"}


class PreviewGenerationError(ValueError):
    """可由前端稳定识别的时间轴预览失败。"""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = True,
        status_code: int = 422,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.status_code = status_code


def _safe_relative_path(raw_path: str) -> str:
    normalized = str(raw_path or "").replace("\\", "/").strip("/")
    path = PurePosixPath(normalized)
    if (
        not normalized
        or path.is_absolute()
        or any(part in {"", ".", ".."} for part in path.parts)
    ):
        raise ValueError(f"无效的相对路径: {raw_path}")
    return path.as_posix()


def _strip_selected_root(paths: list[str]) -> list[str]:
    safe_paths = [_safe_relative_path(path) for path in paths]
    first_parts = {PurePosixPath(path).parts[0] for path in safe_paths}
    if len(first_parts) != 1:
        return safe_paths
    stripped = []
    for path in safe_paths:
        parts = PurePosixPath(path).parts
        stripped.append(PurePosixPath(*parts[1:]).as_posix() if len(parts) > 1 else parts[0])
    return stripped


def _time_code(seconds: float) -> str:
    milliseconds = max(0, int(round(float(seconds) * 1000)))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}{minutes:02d}{secs:02d}{millis:03d}"


def _time_label(seconds: float) -> str:
    milliseconds = max(0, int(round(float(seconds) * 1000)))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    prefix = f"{hours:02d}:" if hours else ""
    return f"{prefix}{minutes:02d}:{secs:02d}.{millis:03d}"


def _safe_file_token(value: str, limit: int = 80) -> str:
    token = re.sub(r"[^0-9A-Za-z._-]+", "-", value).strip("-._")
    return (token or "video")[:limit]


def _subunit_identity(
    recording: RawRecording, transformation: dict, media: dict
) -> dict[str, Any]:
    relative_path = (
        recording.relative_path or recording.filename or Path(recording.original_path).name
    ).replace("\\", "/")
    start_sec = float(transformation.get("start_sec") or 0)
    end_sec = transformation.get("end_sec")
    effective_end = (
        float(end_sec)
        if end_sec is not None
        else float(media.get("duration_sec") or start_sec)
    )
    segment_index = transformation.get("time_segment_index")
    segment_label = transformation.get("time_segment_label")
    time_code = (
        f"T{int(segment_index):02d}"
        if segment_index is not None else "TALL"
    )
    time_range = f"{_time_label(start_sec)}–{_time_label(effective_end)}"
    time_display = f"{time_code} {time_range}"
    if segment_label:
        time_display += f" {segment_label}"

    spatial_code = str(
        transformation.get("spatial_code")
        or transformation.get("label")
        or "FULL"
    )
    spatial_label = str(
        transformation.get("spatial_label")
        or transformation.get("label")
        or "全画面"
    )
    spatial_display = f"{spatial_code} {spatial_label}"
    display_name = f"{relative_path} · {time_display} · {spatial_display}"
    if len(display_name) > 300:
        display_name = f"…{display_name[-299:]}"
    relative_hash = hashlib.sha1(relative_path.encode("utf-8")).hexdigest()[:8]
    technical_name = "__".join([
        _safe_file_token(Path(relative_path).stem, 50),
        relative_hash,
        f"{time_code}_{_time_code(start_sec)}-{_time_code(effective_end)}",
        _safe_file_token(spatial_code, 30),
    ])
    return {
        "schema": "behaviorapp.video-subunit/1.0",
        "source_relative_path": relative_path,
        "source_filename": recording.filename,
        "time_code": time_code,
        "time_range": time_range,
        "time_display": time_display,
        "spatial_code": spatial_code,
        "spatial_label": spatial_label,
        "spatial_display": spatial_display,
        "display_name": display_name,
        "technical_name": technical_name,
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _inspect_video(path: Path) -> dict:
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError(f"无法读取视频: {path}")
    try:
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    finally:
        capture.release()
    if width <= 0 or height <= 0:
        raise ValueError(f"视频尺寸无效: {path}")
    safe_fps = fps if fps > 0 else 30.0
    return {
        "width": width,
        "height": height,
        "fps": round(safe_fps, 6),
        "frame_count": frame_count,
        "duration_sec": round(frame_count / safe_fps, 6) if frame_count > 0 else 0,
    }


def _preview_frame(path: Path) -> bytes:
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError(f"无法读取视频: {path}")
    try:
        ok, frame = capture.read()
    finally:
        capture.release()
    if not ok:
        raise ValueError(f"视频没有可预览画面: {path}")
    encoded, buffer = cv2.imencode(
        ".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 88]
    )
    if not encoded:
        raise ValueError("无法编码视频预览画面")
    return buffer.tobytes()


def _clamp_crop(crop: dict, width: int, height: int) -> dict[str, int]:
    x = int(round(float(crop.get("x", 0))))
    y = int(round(float(crop.get("y", 0))))
    crop_width = int(round(float(crop.get("width", width))))
    crop_height = int(round(float(crop.get("height", height))))
    x = max(0, min(x, width - 1))
    y = max(0, min(y, height - 1))
    crop_width = max(1, min(crop_width, width - x))
    crop_height = max(1, min(crop_height, height - y))
    return {"x": x, "y": y, "width": crop_width, "height": crop_height}


def _activity_mask(
    specification: dict, width: int, height: int
) -> tuple[object, float]:
    """Build a binary activity-region mask in source-video coordinates."""
    import numpy as np

    coordinate_space = str(
        specification.get("coordinate_space", "normalized")
    )
    normalized = coordinate_space == "normalized"

    def x_value(value: object) -> int:
        number = float(value)
        return int(round(number * width if normalized else number))

    def y_value(value: object) -> int:
        number = float(value)
        return int(round(number * height if normalized else number))

    mask = np.zeros((height, width), dtype=np.uint8)
    shape = str(specification.get("shape"))
    if shape == "circle":
        center = specification.get("center") or {}
        cx = x_value(center.get("x", specification.get("cx", 0.5)))
        cy = y_value(center.get("y", specification.get("cy", 0.5)))
        raw_radius = float(specification.get("radius", 0))
        radius = int(round(
            raw_radius * min(width, height) if normalized else raw_radius
        ))
        if radius <= 0:
            raise ValueError("圆形活动区域半径必须大于 0")
        cv2.circle(mask, (cx, cy), radius, 255, thickness=-1)
    elif shape == "ellipse":
        center = specification.get("center") or {}
        cx = x_value(center.get("x", specification.get("cx", 0.5)))
        cy = y_value(center.get("y", specification.get("cy", 0.5)))
        raw_radius_x = float(specification.get("radius_x", 0))
        raw_radius_y = float(specification.get("radius_y", 0))
        radius_x = int(round(
            raw_radius_x * width if normalized else raw_radius_x
        ))
        radius_y = int(round(
            raw_radius_y * height if normalized else raw_radius_y
        ))
        if radius_x <= 0 or radius_y <= 0:
            raise ValueError("椭圆活动区域横轴和纵轴必须大于 0")
        cv2.ellipse(
            mask,
            (cx, cy),
            (radius_x, radius_y),
            0,
            0,
            360,
            255,
            thickness=-1,
        )
    elif shape == "polygon":
        points = []
        for raw_point in specification.get("points") or []:
            if isinstance(raw_point, dict):
                px, py = raw_point.get("x"), raw_point.get("y")
            else:
                px, py = raw_point[0], raw_point[1]
            points.append([x_value(px), y_value(py)])
        if len(points) < 3:
            raise ValueError("多边形活动区域至少需要 3 个点")
        cv2.fillPoly(mask, [np.asarray(points, dtype=np.int32)], 255)
    else:
        raise ValueError(f"不支持的活动区域形状: {shape}")

    margin_px = int(round(float(specification.get("margin_px", 0))))
    if margin_px:
        size = abs(margin_px) * 2 + 1
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
        if margin_px > 0:
            mask = cv2.dilate(mask, kernel, iterations=1)
        else:
            mask = cv2.erode(mask, kernel, iterations=1)

    if bool(specification.get("invert", False)):
        mask = cv2.bitwise_not(mask)
    coverage = float(cv2.countNonZero(mask) / max(width * height, 1))
    if coverage < 0.005:
        raise ValueError("活动区域掩膜面积过小，请重新绘制")
    return mask, coverage


def _transformed_activity_mask(
    transformation: dict, source_media: dict
) -> tuple[object, float]:
    specification = transformation.get("activity_mask")
    if not specification:
        raise ValueError("预处理变换缺少 activity_mask")
    source_width = int(source_media["width"])
    source_height = int(source_media["height"])
    source_mask, _ = _activity_mask(
        specification, source_width, source_height
    )
    crop = _clamp_crop(
        transformation["crop"], source_width, source_height
    )
    x, y = crop["x"], crop["y"]
    output_mask = source_mask[
        y:y + crop["height"], x:x + crop["width"]
    ]
    rotate = int(transformation.get("rotate") or 0)
    if rotate == 90:
        output_mask = cv2.rotate(output_mask, cv2.ROTATE_90_CLOCKWISE)
    elif rotate == 180:
        output_mask = cv2.rotate(output_mask, cv2.ROTATE_180)
    elif rotate == 270:
        output_mask = cv2.rotate(
            output_mask, cv2.ROTATE_90_COUNTERCLOCKWISE
        )
    coverage = float(
        cv2.countNonZero(output_mask) / max(output_mask.size, 1)
    )
    return output_mask, coverage


def _operation_outputs(
    operation: PreprocessOperation, media: dict
) -> list[dict]:
    width, height = int(media["width"]), int(media["height"])
    common = {
        "start_sec": operation.start_sec,
        "end_sec": operation.end_sec,
        "rotate": operation.rotate,
    }
    spatial_outputs: list[dict]
    if operation.type == "grid_split":
        spatial_outputs = []
        for row in range(operation.rows):
            y1 = round(row * height / operation.rows)
            y2 = round((row + 1) * height / operation.rows)
            for col in range(operation.cols):
                x1 = round(col * width / operation.cols)
                x2 = round((col + 1) * width / operation.cols)
                position_index = row * operation.cols + col + 1
                quadrant_names = {
                    (0, 0): "左上",
                    (0, 1): "右上",
                    (1, 0): "左下",
                    (1, 1): "右下",
                }
                position_name = (
                    quadrant_names[(row, col)]
                    if operation.rows == 2 and operation.cols == 2
                    else f"第{row + 1}行第{col + 1}列"
                )
                spatial_outputs.append({
                    **common,
                    "label": f"R{row + 1}C{col + 1}",
                    "spatial_code": f"Q{position_index:02d}-R{row + 1}C{col + 1}",
                    "spatial_label": position_name,
                    "spatial_kind": "grid",
                    "spatial_index": position_index,
                    "grid_row": row + 1,
                    "grid_column": col + 1,
                    "crop": {
                        "x": x1, "y": y1,
                        "width": x2 - x1, "height": y2 - y1,
                    },
                })
    elif operation.type == "crop_rois":
        spatial_outputs = []
        for index, roi in enumerate(operation.rois):
            normalized = str(roi.get("coordinate_space", "pixel")) == "normalized"
            crop = {
                "x": float(roi.get("x", 0)) * width if normalized else roi.get("x", 0),
                "y": float(roi.get("y", 0)) * height if normalized else roi.get("y", 0),
                "width": float(roi.get("width", 1)) * width if normalized else roi.get("width", width),
                "height": float(roi.get("height", 1)) * height if normalized else roi.get("height", height),
            }
            spatial_outputs.append({
                **common,
                "label": str(roi.get("label") or f"ROI{index + 1}"),
                "spatial_code": f"ROI{index + 1:02d}",
                "spatial_label": str(roi.get("label") or f"自定义区域 {index + 1}"),
                "spatial_kind": "roi",
                "spatial_index": index + 1,
                "crop": _clamp_crop(crop, width, height),
            })
    elif operation.type == "activity_mask":
        shape = str((operation.mask or {}).get("shape", "region")).upper()
        spatial_outputs = [{
            **common,
            "label": f"MASK_{shape}",
            "spatial_code": f"MASK-{shape}",
            "spatial_label": "圆形活动区" if shape == "CIRCLE" else "多边形活动区",
            "spatial_kind": "mask",
            "spatial_index": 1,
            "crop": {"x": 0, "y": 0, "width": width, "height": height},
            "activity_mask": operation.mask,
        }]
    else:
        spatial_outputs = [{
            **common,
            "label": "FULL",
            "spatial_code": "FULL",
            "spatial_label": "全画面",
            "spatial_kind": "full",
            "spatial_index": 1,
            "crop": {"x": 0, "y": 0, "width": width, "height": height},
        }]

    if not operation.time_segments:
        return spatial_outputs
    outputs: list[dict] = []
    for index, segment in enumerate(operation.time_segments, start=1):
        segment_label = str(segment.get("label") or f"T{index}")
        for spatial in spatial_outputs:
            outputs.append({
                **spatial,
                "label": f"{segment_label}_{spatial['label']}",
                "start_sec": float(segment.get("start_sec", 0)),
                "end_sec": float(segment["end_sec"]),
                "time_segment_index": index,
                "time_segment_label": segment_label,
            })
    return outputs


def _materialize_video(
    source: Path,
    destination: Path,
    transformation: dict,
    source_media: dict,
    progress_callback: Callable[[int, int], None] | None = None,
) -> dict:
    capture = cv2.VideoCapture(str(source))
    if not capture.isOpened():
        raise ValueError(f"无法打开原始录像: {source}")
    fps = float(source_media.get("fps") or 30)
    start_frame = max(0, int(round(float(transformation.get("start_sec") or 0) * fps)))
    end_sec = transformation.get("end_sec")
    end_frame = (
        int(round(float(end_sec) * fps))
        if end_sec is not None else int(source_media.get("frame_count") or 0)
    )
    capture.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

    crop = _clamp_crop(
        transformation["crop"],
        int(source_media["width"]),
        int(source_media["height"]),
    )
    rotate = int(transformation.get("rotate") or 0)
    output_width, output_height = crop["width"], crop["height"]
    if rotate in (90, 270):
        output_width, output_height = output_height, output_width

    track_mask = None
    mask_path = transformation.get("mask_path")
    if mask_path:
        mask_image = imread_cn(str(mask_path))
        if mask_image is None:
            capture.release()
            raise ValueError("无法读取活动区域掩膜")
        track_mask = cv2.cvtColor(mask_image, cv2.COLOR_BGR2GRAY)
        if track_mask.shape != (output_height, output_width):
            capture.release()
            raise ValueError("活动区域掩膜尺寸与输出视频不一致")
        _, track_mask = cv2.threshold(
            track_mask, 127, 255, cv2.THRESH_BINARY
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(
        str(destination),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (output_width, output_height),
    )
    if not writer.isOpened():
        capture.release()
        raise ValueError("本机 OpenCV 无法创建 MP4 预处理产物")

    written = 0
    frame_index = start_frame
    expected_frames = max(
        1,
        (end_frame - start_frame)
        if end_frame > 0
        else int(source_media.get("frame_count") or 1) - start_frame,
    )
    if progress_callback:
        progress_callback(0, expected_frames)
    try:
        while True:
            if end_frame > 0 and frame_index >= end_frame:
                break
            ok, frame = capture.read()
            if not ok:
                break
            x, y = crop["x"], crop["y"]
            cropped = frame[y:y + crop["height"], x:x + crop["width"]]
            if rotate == 90:
                cropped = cv2.rotate(cropped, cv2.ROTATE_90_CLOCKWISE)
            elif rotate == 180:
                cropped = cv2.rotate(cropped, cv2.ROTATE_180)
            elif rotate == 270:
                cropped = cv2.rotate(cropped, cv2.ROTATE_90_COUNTERCLOCKWISE)
            if track_mask is not None:
                cropped = cv2.bitwise_and(
                    cropped, cropped, mask=track_mask
                )
            writer.write(cropped)
            written += 1
            frame_index += 1
            if progress_callback and (
                written == expected_frames or written % 60 == 0
            ):
                progress_callback(written, expected_frames)
    finally:
        capture.release()
        writer.release()
    if written == 0:
        destination.unlink(missing_ok=True)
        raise ValueError("预处理时间范围内没有可写入帧")
    if progress_callback:
        progress_callback(written, max(written, expected_frames))
    return {
        "width": output_width,
        "height": output_height,
        "fps": fps,
        "frame_count": written,
        "duration_sec": round(written / fps, 6),
    }

def _frame_at(path: Path, time_sec: float, max_width: int = 960) -> bytes:
    """读取原片指定时间的预览帧；切点精定位始终直接读取原片。"""
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError(f"无法读取视频: {path}")
    try:
        capture.set(cv2.CAP_PROP_POS_MSEC, max(0.0, float(time_sec)) * 1000)
        ok, frame = capture.read()
    finally:
        capture.release()
    if not ok or frame is None:
        raise ValueError("无法读取指定时间的视频帧")
    if frame.shape[1] > max_width:
        scale = max_width / frame.shape[1]
        frame = cv2.resize(
            frame,
            (max_width, max(1, round(frame.shape[0] * scale))),
            interpolation=cv2.INTER_AREA,
        )
    ok, encoded = cv2.imencode(
        ".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 82]
    )
    if not ok:
        raise ValueError("无法编码视频预览帧")
    return encoded.tobytes()


def _scan_preview(path: Path, sample_interval_sec: float = 1.0) -> dict[str, Any]:
    """提取低频亮度/运动曲线并提出技术切点候选，不赋予实验语义。"""
    import numpy as np

    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise PreviewGenerationError(
            "VIDEO_OPEN_FAILED",
            "无法打开视频。请检查文件是否仍存在，以及本机是否支持该视频编码。",
        )
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 30.0)
    frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    duration = frame_count / fps if frame_count > 0 else 0.0
    interval = max(0.25, float(sample_interval_sec or 1.0))
    step = max(1, round(interval * fps))
    samples: list[dict[str, float]] = []
    previous = None
    index = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if index % step == 0:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                gray = cv2.resize(gray, (160, 120), interpolation=cv2.INTER_AREA)
                brightness = float(np.mean(gray))
                motion = (
                    float(np.mean(cv2.absdiff(gray, previous)))
                    if previous is not None else 0.0
                )
                samples.append({
                    "time_sec": round(index / fps, 3),
                    "brightness": round(brightness, 3),
                    "motion": round(motion, 3),
                })
                previous = gray
            index += 1
    finally:
        capture.release()
    if not samples:
        raise PreviewGenerationError(
            "NO_READABLE_FRAMES",
            "视频容器可以打开，但没有解码出可用于时间轴的画面。",
        )
    brightness_delta = np.abs(np.diff(
        np.asarray([item["brightness"] for item in samples], dtype=float),
        prepend=samples[0]["brightness"],
    ))
    motion_values = np.asarray(
        [item["motion"] for item in samples], dtype=float
    )
    brightness_threshold = max(
        15.0,
        float(np.percentile(brightness_delta, 90)) if len(brightness_delta) > 3 else 15.0,
    )
    motion_threshold = max(
        8.0,
        float(np.percentile(motion_values, 92)) if len(motion_values) > 3 else 8.0,
    )
    candidates = []
    last_time = -10**9
    for index, sample in enumerate(samples):
        b_delta = float(brightness_delta[index])
        motion = float(sample["motion"])
        if b_delta < brightness_threshold and motion < motion_threshold:
            continue
        if sample["time_sec"] - last_time < 5.0:
            continue
        reason = "亮度突变" if b_delta >= brightness_threshold else "运动变化"
        if b_delta >= brightness_threshold and motion >= motion_threshold:
            reason = "亮度与运动同时变化"
        magnitude = max(
            b_delta / max(brightness_threshold, 1.0),
            motion / max(motion_threshold, 1.0),
        )
        candidates.append({
            "time_sec": sample["time_sec"],
            "reason": reason,
            "confidence": round(min(0.99, 0.5 + max(0.0, magnitude - 1) * 0.2), 3),
            "brightness_delta": round(b_delta, 3),
            "motion": round(motion, 3),
        })
        last_time = sample["time_sec"]
    return {
        "schema_version": "behaviorapp.preprocessing-preview/1.0",
        "width": width,
        "height": height,
        "fps": round(fps, 6),
        "frame_count": frame_count,
        "duration_sec": round(duration, 3),
        "sample_interval_sec": round(step / fps, 3),
        "brightness_threshold": round(brightness_threshold, 3),
        "motion_threshold": round(motion_threshold, 3),
        "samples": samples,
        "candidates": candidates,
    }
