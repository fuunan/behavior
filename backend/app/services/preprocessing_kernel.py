"""R3 预处理实现内核。

该模块保留经过既有端到端测试验证的媒体算法与数据库实现。外部适配层不得直接
依赖本模块；所有调用必须经由七个职责服务或 ``PreprocessingService`` 兼容门面。
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
from pathlib import Path, PurePosixPath
import re
import shutil
from typing import Any, Callable
from uuid import uuid4

import cv2
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.experiment import (
    AnalysisResult, Experiment, ExperimentFile, ExperimentMouse,
)
from backend.app.models.mouse import Mouse
from backend.app.models.preprocessing import (
    AssetAssignment, PreprocessOutput, PreprocessRecipe, PreprocessRun,
    RawAcquisition, RawRecording,
)
from backend.app.models.project import Project
from backend.app.schemas.preprocessing import (
    AssetAssignmentCreate, PreprocessOperation,
)
from backend.app.pipeline.file_utils import imread_cn, imwrite_cn
from backend.app.storage.local import LocalFileStore
from backend.app.services.workflow_service import WorkflowService
from backend.app.services.observation_service import ObservationService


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


class _PreprocessingServiceCore:
    def __init__(
        self,
        db: AsyncSession,
        store: LocalFileStore,
        raw_library_root: str | Path | None = None,
    ):
        self.db = db
        self.store = store
        self.raw_library_root = Path(
            raw_library_root or "./raw"
        ).expanduser().resolve()
        self.raw_library_root.mkdir(parents=True, exist_ok=True)

    def recording_path(self, recording: RawRecording) -> Path:
        """解析可随项目整体移动的原始录像路径。"""
        if recording.storage_key:
            relative = _safe_relative_path(recording.storage_key)
            path = self.raw_library_root.joinpath(
                *PurePosixPath(relative).parts
            ).resolve()
            if (
                path != self.raw_library_root
                and self.raw_library_root not in path.parents
            ):
                raise ValueError("Raw 素材路径超出项目素材区")
            return path
        return Path(recording.original_path).expanduser().resolve()

    async def register_recordings(
        self,
        project_id: int,
        paths: list[str],
        *,
        relative_paths: list[str] | None = None,
        source_kind: str = "linked",
        upload_batch_id: str | None = None,
        storage_keys: list[str] | None = None,
        acquisition_id: int | None = None,
    ) -> list[RawRecording]:
        project = await self.db.get(Project, project_id)
        if project is None:
            raise ValueError("项目不存在")
        recordings = []
        if relative_paths is not None and len(relative_paths) != len(paths):
            raise ValueError("视频文件与相对路径数量不一致")
        if storage_keys is not None and len(storage_keys) != len(paths):
            raise ValueError("视频文件与素材库存储键数量不一致")
        for index, raw_path in enumerate(paths):
            path = Path(raw_path).expanduser().resolve()
            if not path.is_file():
                raise ValueError(f"录像文件不存在: {path}")
            if path.suffix.lower() not in VIDEO_SUFFIXES:
                raise ValueError(f"不支持的视频格式: {path.suffix}")
            existing = await self.db.execute(
                select(RawRecording).where(
                    RawRecording.project_id == project_id,
                    (
                        RawRecording.storage_key
                        == _safe_relative_path(storage_keys[index])
                        if storage_keys is not None
                        else RawRecording.original_path == str(path)
                    ),
                )
            )
            recording = existing.scalar_one_or_none()
            relative_path = (
                _safe_relative_path(relative_paths[index])
                if relative_paths is not None else path.name
            )
            storage_key = (
                _safe_relative_path(storage_keys[index])
                if storage_keys is not None else ""
            )
            if recording is None:
                media = await asyncio.to_thread(_inspect_video, path)
                checksum = await asyncio.to_thread(_sha256, path)
                recording = RawRecording(
                    project_id=project_id,
                    original_path=str(path),
                    filename=path.name,
                    relative_path=relative_path,
                    source_kind=source_kind,
                    upload_batch_id=upload_batch_id,
                    acquisition_id=acquisition_id,
                    storage_key=storage_key,
                    display_name=path.name,
                    file_size=path.stat().st_size,
                    checksum=checksum,
                    media_info=media,
                    status="inspected",
                )
                self.db.add(recording)
                await self.db.flush()
            elif not recording.relative_path:
                recording.relative_path = relative_path
            if acquisition_id is not None:
                recording.acquisition_id = acquisition_id
            recordings.append(recording)
        return recordings

    async def upload_recordings(
        self,
        project_id: int,
        files: list[Any],
        relative_paths: list[str],
    ) -> list[RawRecording]:
        if await self.db.get(Project, project_id) is None:
            raise ValueError("项目不存在")
        if not files or len(files) != len(relative_paths):
            raise ValueError("视频文件与相对路径数量不一致")
        normalized_paths = _strip_selected_root(relative_paths)
        for relative_path in normalized_paths:
            suffix = PurePosixPath(relative_path).suffix.lower()
            if suffix not in VIDEO_SUFFIXES:
                raise ValueError(f"不支持的视频格式: {suffix}")

        batch_id = uuid4().hex
        now = datetime.now(timezone.utc)
        batch_key = f"originals/{now:%Y/%m}/{batch_id}"
        batch_root = self.raw_library_root.joinpath(
            *PurePosixPath(batch_key).parts
        ).resolve()
        batch_root.mkdir(parents=True, exist_ok=True)
        stored_paths: list[str] = []
        storage_keys: list[str] = []
        try:
            for upload, relative_path in zip(files, normalized_paths):
                destination = batch_root.joinpath(
                    *PurePosixPath(relative_path).parts
                ).resolve()
                if batch_root not in destination.parents:
                    raise ValueError("上传相对路径超出 Raw 素材区")
                destination.parent.mkdir(parents=True, exist_ok=True)
                stored_paths.append(str(destination))
                storage_keys.append(
                    f"{batch_key}/{relative_path}"
                )
                with destination.open("wb") as handle:
                    while chunk := await upload.read(1024 * 1024):
                        handle.write(chunk)
                await upload.close()
                if destination.stat().st_size <= 0:
                    raise ValueError(f"视频文件为空: {relative_path}")
            return await self.register_recordings(
                project_id,
                stored_paths,
                relative_paths=normalized_paths,
                source_kind="uploaded",
                upload_batch_id=batch_id,
                storage_keys=storage_keys,
            )
        except Exception:
            for raw_path in stored_paths:
                path = Path(raw_path)
                if path.is_file() and batch_root in path.resolve().parents:
                    path.unlink()
            raise

    async def list_recordings(
        self,
        project_id: int | None = None,
        *,
        include_deleted: bool = False,
        query_text: str = "",
    ) -> list[RawRecording]:
        query = select(RawRecording).order_by(RawRecording.id.desc())
        if project_id is not None:
            query = query.where(RawRecording.project_id == project_id)
        if not include_deleted:
            query = query.where(RawRecording.status != "deleted")
        if query_text.strip():
            token = f"%{query_text.strip()}%"
            query = query.where(
                RawRecording.display_name.ilike(token)
                | RawRecording.relative_path.ilike(token)
                | RawRecording.notes.ilike(token)
            )
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def sync_library(
        self,
        project_id: int,
        *,
        acquisition_id: int | None = None,
    ) -> list[RawRecording]:
        """登记 raw/originals 中尚未进入数据库的原片，不复制或改写文件。"""
        originals = (self.raw_library_root / "originals").resolve()
        originals.mkdir(parents=True, exist_ok=True)
        paths = sorted(
            path for path in originals.rglob("*")
            if path.is_file() and path.suffix.lower() in VIDEO_SUFFIXES
        )
        if not paths:
            return []
        relative_paths = [
            path.relative_to(originals).as_posix() for path in paths
        ]
        storage_keys = [
            path.relative_to(self.raw_library_root).as_posix()
            for path in paths
        ]
        existing_result = await self.db.execute(select(RawRecording))
        existing_recordings = list(existing_result.scalars().all())
        by_storage_key = {
            item.storage_key: item
            for item in existing_recordings
            if item.storage_key
        }
        stale_by_signature: dict[tuple[str, int], list[RawRecording]] = {}
        for item in existing_recordings:
            if item.status == "deleted":
                continue
            try:
                path_exists = self.recording_path(item).is_file()
            except (OSError, ValueError):
                path_exists = False
            if path_exists:
                continue
            stale_by_signature.setdefault(
                (item.filename, int(item.file_size or 0)), []
            ).append(item)

        recordings: list[RawRecording] = []
        for path, relative_path, storage_key in zip(
            paths, relative_paths, storage_keys
        ):
            exact = by_storage_key.get(storage_key)
            if exact is not None:
                # original_path is a compatibility/diagnostic field. Keep it
                # canonical as well so a moved application never displays a
                # stale or mojibake absolute path.
                if exact.original_path != str(path):
                    exact.original_path = str(path)
                if exact.relative_path != relative_path:
                    exact.relative_path = relative_path
                if acquisition_id is not None:
                    exact.acquisition_id = acquisition_id
                continue

            # Older Windows imports could replace non-ASCII directory names
            # before they reached SQLite. Repair a uniquely identifiable,
            # unreadable record in place instead of creating a duplicate Raw
            # asset and losing its stable lineage ID.
            signature = (path.name, int(path.stat().st_size))
            stale = stale_by_signature.get(signature, [])
            if len(stale) == 1:
                repaired = stale[0]
                repaired.original_path = str(path)
                repaired.relative_path = relative_path
                repaired.storage_key = storage_key
                repaired.source_kind = "library_import"
                repaired.upload_batch_id = "library-sync-repaired"
                repaired.status = "inspected"
                if acquisition_id is not None:
                    repaired.acquisition_id = acquisition_id
                recordings.append(repaired)
                by_storage_key[storage_key] = repaired
                stale_by_signature[signature] = []
                continue

            try:
                recordings.extend(await self.register_recordings(
                    project_id,
                    [str(path)],
                    relative_paths=[relative_path],
                    source_kind="library_import",
                    upload_batch_id="library-sync",
                    storage_keys=[storage_key],
                    acquisition_id=acquisition_id,
                ))
            except ValueError:
                # 目录同步不因一份损坏或不完整的视频放弃已检查的其他素材。
                continue
        return recordings

    async def update_recording(
        self, recording_id: int, changes: dict[str, Any]
    ) -> RawRecording:
        recording = await self.db.get(RawRecording, recording_id)
        if recording is None:
            raise ValueError("Raw 素材不存在")
        for field in ("display_name", "captured_at", "notes", "tags"):
            if field in changes and changes[field] is not None:
                value = changes[field]
                if field == "tags":
                    value = sorted({
                        str(item).strip() for item in value
                        if str(item).strip()
                    })
                setattr(recording, field, value)
        await self.db.flush()
        return recording

    async def delete_recording(self, recording_id: int) -> RawRecording:
        recording = await self.db.get(RawRecording, recording_id)
        if recording is None:
            raise ValueError("Raw 素材不存在")
        output_count = int((await self.db.execute(
            select(func.count(PreprocessOutput.id)).where(
                PreprocessOutput.recording_id == recording_id
            )
        )).scalar_one())
        if output_count:
            raise ValueError(
                f"该原片已有 {output_count} 个预处理子单元，"
                "为保证小鼠实验溯源关系，不能删除原文件"
            )
        path = self.recording_path(recording)
        if recording.storage_key and path.is_file():
            timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            trash_key = (
                f"trash/{timestamp}/{recording.id}/"
                f"{PurePosixPath(recording.storage_key).name}"
            )
            destination = self.raw_library_root.joinpath(
                *PurePosixPath(trash_key).parts
            ).resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(shutil.move, str(path), str(destination))
            recording.storage_key = trash_key
            recording.original_path = str(destination)
        recording.status = "deleted"
        await self.db.flush()
        return recording

    async def recording_lineage(self, recording_id: int) -> dict[str, Any]:
        recording = await self.db.get(RawRecording, recording_id)
        if recording is None:
            raise ValueError("Raw 素材不存在")
        rows = (await self.db.execute(
            select(
                PreprocessOutput,
                AssetAssignment,
                Mouse.mouse_id,
                Experiment.name,
                Experiment.paradigm,
                ExperimentMouse.repeat_number,
                ExperimentMouse.performed_at,
            )
            .outerjoin(
                AssetAssignment,
                AssetAssignment.output_id == PreprocessOutput.id,
            )
            .outerjoin(Mouse, Mouse.id == AssetAssignment.mouse_id)
            .outerjoin(
                Experiment, Experiment.id == AssetAssignment.experiment_id
            )
            .outerjoin(
                ExperimentMouse,
                ExperimentMouse.id == AssetAssignment.experiment_record_id,
            )
            .where(PreprocessOutput.recording_id == recording_id)
            .order_by(PreprocessOutput.id, AssetAssignment.id)
        )).all()
        outputs: dict[int, dict[str, Any]] = {}
        for (
            output, assignment, mouse_label, experiment_name, paradigm,
            repeat_number, performed_at,
        ) in rows:
            item = outputs.setdefault(output.id, {
                "id": output.id,
                "name": output.name,
                "is_virtual": output.is_virtual,
                "qc_status": output.qc_status,
                "identity": (output.transformation or {}).get("identity") or {},
                "assignments": [],
            })
            if assignment is not None:
                item["assignments"].append({
                    "id": assignment.id,
                    "mouse_id": assignment.mouse_id,
                    "mouse_label": mouse_label,
                    "experiment_id": assignment.experiment_id,
                    "experiment_name": experiment_name,
                    "experiment_record_id": assignment.experiment_record_id,
                    "paradigm": paradigm,
                    "repeat_number": repeat_number,
                    "performed_at": performed_at,
                    "slot_key": assignment.slot_key,
                    "session_number": assignment.session_number,
                    "trial_number": assignment.trial_number,
                    "role": assignment.role,
                    "assigned_at": assignment.created_at,
                })
        output_items = list(outputs.values())
        return {
            "recording_id": recording.id,
            "output_count": len(output_items),
            "assignment_count": sum(
                len(item["assignments"]) for item in output_items
            ),
            "outputs": output_items,
        }

    async def create_acquisition(
        self,
        *,
        project_id: int | None,
        name: str,
        paradigm: str,
        acquired_at: datetime | None,
        notes: str,
        recording_ids: list[int],
        assignment_rules: list[dict[str, Any]],
        created_by: int | None,
    ) -> RawAcquisition:
        if project_id is not None and await self.db.get(Project, project_id) is None:
            raise ValueError("采集记录所选项目不存在")
        item = RawAcquisition(
            project_id=project_id,
            name=name.strip(),
            paradigm=paradigm.strip().upper(),
            acquired_at=acquired_at,
            notes=notes,
            assignment_rules=assignment_rules,
            status="draft",
            created_by=created_by,
        )
        self.db.add(item)
        await self.db.flush()
        await self._set_acquisition_recordings(item, recording_ids)
        await self._validate_assignment_rules(item, assignment_rules)
        return item

    async def update_acquisition(
        self, acquisition_id: int, changes: dict[str, Any]
    ) -> RawAcquisition:
        item = await self.db.get(RawAcquisition, acquisition_id)
        if item is None:
            raise ValueError("采集记录不存在")
        recording_ids = changes.pop("recording_ids", None)
        for field in (
            "name", "paradigm", "acquired_at", "notes", "status",
            "assignment_rules",
        ):
            if field in changes and changes[field] is not None:
                value = changes[field]
                if field == "paradigm":
                    value = str(value).strip().upper()
                setattr(item, field, value)
        if recording_ids is not None:
            await self._set_acquisition_recordings(item, recording_ids)
        await self._validate_assignment_rules(
            item, list(item.assignment_rules or [])
        )
        await self.db.flush()
        return item

    async def _set_acquisition_recordings(
        self, item: RawAcquisition, recording_ids: list[int]
    ) -> None:
        if not recording_ids:
            return
        result = await self.db.execute(
            select(RawRecording).where(RawRecording.id.in_(recording_ids))
        )
        recordings = list(result.scalars().all())
        if len(recordings) != len(set(recording_ids)):
            raise ValueError("采集记录包含不存在的 Raw 素材")
        for recording in recordings:
            recording.acquisition_id = item.id
            if item.acquired_at and recording.captured_at is None:
                recording.captured_at = item.acquired_at

    async def _validate_assignment_rules(
        self, item: RawAcquisition, rules: list[dict[str, Any]]
    ) -> None:
        recording_ids = set((await self.db.execute(
            select(RawRecording.id).where(
                RawRecording.acquisition_id == item.id
            )
        )).scalars().all())
        for index, rule in enumerate(rules, start=1):
            match = rule.get("match") or {}
            target = rule.get("target") or {}
            recording_id = int(match.get("recording_id") or 0)
            if recording_id not in recording_ids:
                raise ValueError(f"第 {index} 条规则未指向本次采集的原片")
            required = {"experiment_id", "mouse_id", "slot_key"}
            if not required.issubset(target):
                raise ValueError(
                    f"第 {index} 条规则缺少 experiment_id、mouse_id 或 slot_key"
                )
            experiment = await self.db.get(
                Experiment, int(target["experiment_id"])
            )
            mouse = await self.db.get(Mouse, int(target["mouse_id"]))
            if experiment is None or mouse is None:
                raise ValueError(f"第 {index} 条规则的实验或小鼠不存在")
            if (
                item.project_id is not None
                and (
                    experiment.project_id != item.project_id
                    or mouse.project_id != item.project_id
                )
            ):
                raise ValueError(f"第 {index} 条规则目标不属于采集记录项目")

    async def list_acquisitions(
        self, project_id: int | None = None
    ) -> list[RawAcquisition]:
        query = select(RawAcquisition).order_by(RawAcquisition.id.desc())
        if project_id is not None:
            query = query.where(RawAcquisition.project_id == project_id)
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def acquisition_drafts(
        self, acquisition_id: int
    ) -> list[dict[str, Any]]:
        item = await self.db.get(RawAcquisition, acquisition_id)
        if item is None:
            raise ValueError("采集记录不存在")
        recording_ids = list((await self.db.execute(
            select(RawRecording.id).where(
                RawRecording.acquisition_id == item.id
            )
        )).scalars().all())
        if not recording_ids:
            return []
        outputs = list((await self.db.execute(
            select(PreprocessOutput).where(
                PreprocessOutput.recording_id.in_(recording_ids)
            ).order_by(PreprocessOutput.id)
        )).scalars().all())
        existing_output_ids = set((await self.db.execute(
            select(AssetAssignment.output_id).where(
                AssetAssignment.output_id.in_([item.id for item in outputs])
            )
        )).scalars().all()) if outputs else set()
        drafts = []
        rules = list(item.assignment_rules or [])
        for output in outputs:
            identity = (output.transformation or {}).get("identity") or {}
            matched = [
                rule for rule in rules
                if self._rule_matches_output(rule, output, identity)
            ]
            status = (
                "assigned" if output.id in existing_output_ids
                else "ready" if len(matched) == 1
                else "unmatched" if not matched
                else "conflict"
            )
            drafts.append({
                "output_id": output.id,
                "output_name": output.name,
                "recording_id": output.recording_id,
                "identity": identity,
                "status": status,
                "target": (matched[0].get("target") or {}) if len(matched) == 1 else None,
                "matched_rule_count": len(matched),
            })
        return drafts

    @staticmethod
    def _rule_matches_output(
        rule: dict[str, Any],
        output: PreprocessOutput,
        identity: dict[str, Any],
    ) -> bool:
        match = rule.get("match") or {}
        if int(match.get("recording_id") or 0) != output.recording_id:
            return False
        for field in ("time_code", "spatial_code"):
            expected = match.get(field)
            if expected not in (None, "", "*") and identity.get(field) != expected:
                return False
        return True

    async def confirm_acquisition_drafts(
        self,
        acquisition_id: int,
        output_ids: list[int],
        *,
        assigned_by: int | None,
    ) -> list[AssetAssignment]:
        drafts = await self.acquisition_drafts(acquisition_id)
        selected = set(output_ids) if output_ids else {
            int(item["output_id"]) for item in drafts if item["status"] == "ready"
        }
        ready = {
            int(item["output_id"]): item
            for item in drafts if item["status"] == "ready"
        }
        invalid = selected - set(ready)
        if invalid:
            raise ValueError(
                f"以下子单元未处于可确认状态: {sorted(invalid)}"
            )
        assignments = []
        for output_id in sorted(selected):
            target = ready[output_id]["target"] or {}
            assignments.append(await self.assign(
                AssetAssignmentCreate(
                    output_id=output_id,
                    experiment_id=int(target["experiment_id"]),
                    mouse_id=int(target["mouse_id"]),
                    slot_key=str(target["slot_key"]),
                    session_number=target.get("session_number"),
                    trial_number=target.get("trial_number"),
                    role=str(target.get("role") or "focal"),
                    assignment_note=str(
                        target.get("assignment_note")
                        or "由已确认的 Raw 采集记录自动生成"
                    ),
                ),
                assigned_by=assigned_by,
            ))
        acquisition = await self.db.get(RawAcquisition, acquisition_id)
        if acquisition is not None and assignments:
            acquisition.status = "confirmed"
        return assignments

    async def preview_frame(self, recording_id: int) -> bytes:
        recording = await self.db.get(RawRecording, recording_id)
        if recording is None:
            raise ValueError("原始录像不存在")
        path = self.recording_path(recording)
        if not path.is_file():
            raise ValueError("Raw 素材文件已丢失或尚未迁移")
        return await asyncio.to_thread(
            _preview_frame, path
        )

    async def preview_frame_at(
        self,
        recording_id: int,
        time_sec: float,
        max_width: int = 960,
    ) -> bytes:
        recording = await self.db.get(RawRecording, recording_id)
        if recording is None:
            raise ValueError("原始录像不存在")
        path = self.recording_path(recording)
        if not path.is_file():
            raise ValueError("Raw 素材文件已丢失或尚未迁移")
        return await asyncio.to_thread(
            _frame_at, path, time_sec, max_width
        )

    async def preview_manifest(
        self,
        recording_id: int,
        sample_interval_sec: float = 1.0,
    ) -> dict[str, Any]:
        recording = await self.db.get(RawRecording, recording_id)
        if recording is None:
            raise PreviewGenerationError(
                "RECORDING_NOT_FOUND",
                "原始录像记录不存在。",
                retryable=False,
                status_code=404,
            )
        path = self.recording_path(recording)
        if not path.is_file():
            raise PreviewGenerationError(
                "MEDIA_FILE_MISSING",
                "Raw 素材文件已丢失或尚未迁移。",
                retryable=False,
                status_code=404,
            )
        try:
            return await asyncio.to_thread(
                _scan_preview, path, sample_interval_sec
            )
        except PreviewGenerationError:
            raise
        except Exception as error:
            raise PreviewGenerationError(
                "PREVIEW_SCAN_FAILED",
                f"扫描视频亮度与运动变化时失败：{error}",
            ) from error

    async def preview_output_frame(self, output_id: int) -> bytes:
        output = await self.db.get(PreprocessOutput, output_id)
        if output is None:
            raise ValueError("预处理产物不存在")
        recording = await self.db.get(RawRecording, output.recording_id)
        if recording is None:
            raise ValueError("原始录像不存在")

        def render() -> bytes:
            transform = output.transformation or {}
            source = self.recording_path(recording)
            capture = cv2.VideoCapture(str(source))
            if not capture.isOpened():
                raise ValueError("无法读取原始录像")
            fps = float((recording.media_info or {}).get("fps") or 30)
            capture.set(
                cv2.CAP_PROP_POS_FRAMES,
                max(0, int(float(transform.get("start_sec") or 0) * fps)),
            )
            ok, frame = capture.read()
            capture.release()
            if not ok:
                raise ValueError("无法读取产物预览帧")
            crop = _clamp_crop(
                transform["crop"], frame.shape[1], frame.shape[0]
            )
            frame = frame[
                crop["y"]:crop["y"] + crop["height"],
                crop["x"]:crop["x"] + crop["width"],
            ]
            rotate = int(transform.get("rotate") or 0)
            if rotate == 90:
                frame = cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
            elif rotate == 180:
                frame = cv2.rotate(frame, cv2.ROTATE_180)
            elif rotate == 270:
                frame = cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
            mask_path = transform.get("mask_path")
            if mask_path:
                mask = imread_cn(mask_path)
                if mask is not None:
                    gray = cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
                    frame = cv2.bitwise_and(frame, frame, mask=gray)
            ok, encoded = cv2.imencode(".jpg", frame)
            if not ok:
                raise ValueError("无法编码产物预览帧")
            return encoded.tobytes()

        return await asyncio.to_thread(render)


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


class PreprocessingService(_PreprocessingServiceCore):
    async def create_recipe(
        self,
        project_id: int,
        name: str,
        operations: list[PreprocessOperation],
        materialize: bool,
    ) -> PreprocessRecipe:
        if await self.db.get(Project, project_id) is None:
            raise ValueError("项目不存在")
        recipe = PreprocessRecipe(
            project_id=project_id,
            name=name,
            operations=[operation.model_dump() for operation in operations],
            materialize=materialize,
        )
        self.db.add(recipe)
        await self.db.flush()
        return recipe

    async def list_recipes(
        self, project_id: int | None = None
    ) -> list[PreprocessRecipe]:
        query = select(PreprocessRecipe).order_by(PreprocessRecipe.id.desc())
        if project_id is not None:
            query = query.where(PreprocessRecipe.project_id == project_id)
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def execute(
        self,
        recording_id: int,
        recipe_id: int,
        progress_callback: Callable[[float], None] | None = None,
    ) -> tuple[PreprocessRun, list[PreprocessOutput]]:
        recording = await self.db.get(RawRecording, recording_id)
        recipe = await self.db.get(PreprocessRecipe, recipe_id)
        if recording is None or recipe is None:
            raise ValueError("原始录像或预处理配方不存在")
        run = PreprocessRun(
            recording_id=recording.id,
            recipe_id=recipe.id,
            status="running",
            provenance={
                "schema": "behaviorapp.preprocess-run/1.0",
                "recording_checksum": recording.checksum,
                "recipe": recipe.operations,
                "started_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        self.db.add(run)
        await self.db.flush()

        try:
            transformations: list[dict] = []
            for raw_operation in recipe.operations or []:
                operation = PreprocessOperation.model_validate(raw_operation)
                transformations.extend(
                    _operation_outputs(operation, recording.media_info or {})
                )
            if not transformations:
                raise ValueError("配方没有生成任何预处理产物")

            outputs = []
            output_dir = self.store.ensure_dir(
                f"preprocessing/{recording.id}/{uuid4().hex}"
            )
            source = self.recording_path(recording)
            if progress_callback:
                progress_callback(0.0)
            for index, transformation in enumerate(transformations, start=1):
                transformation = dict(transformation)
                identity = _subunit_identity(
                    recording, transformation, recording.media_info or {}
                )
                transformation["identity"] = identity
                technical_name = identity["technical_name"]
                mask_coverage = None
                if transformation.get("activity_mask"):
                    mask, mask_coverage = await asyncio.to_thread(
                        _transformed_activity_mask,
                        transformation,
                        recording.media_info,
                    )
                    mask_path = output_dir / f"{technical_name}__mask.png"
                    if not imwrite_cn(str(mask_path), mask):
                        raise ValueError("无法保存活动区域掩膜")
                    transformation["mask_path"] = str(mask_path.resolve())
                    transformation["mask_coverage"] = round(
                        mask_coverage, 6
                    )
                if recipe.materialize:
                    path = output_dir / f"{technical_name}.mp4"
                    def report_frames(
                        completed: int,
                        total: int,
                        output_index: int = index,
                    ) -> None:
                        if progress_callback:
                            progress_callback(min(
                                1.0,
                                (
                                    output_index - 1
                                    + completed / max(total, 1)
                                ) / len(transformations),
                            ))
                    media = await asyncio.to_thread(
                        _materialize_video,
                        source,
                        path,
                        transformation,
                        recording.media_info,
                        report_frames,
                    )
                    checksum = await asyncio.to_thread(_sha256, path)
                    is_virtual = False
                    qc_status = (
                        "warning"
                        if mask_coverage is not None
                        and (mask_coverage < 0.03 or mask_coverage > 0.95)
                        else "passed"
                    )
                else:
                    path = source
                    crop = transformation["crop"]
                    rotated = int(transformation.get("rotate") or 0) in (90, 270)
                    fps = float(recording.media_info.get("fps") or 0)
                    start_sec = float(transformation.get("start_sec") or 0)
                    end_sec = transformation.get("end_sec")
                    duration = max(
                        0.0,
                        (
                            float(end_sec)
                            if end_sec is not None
                            else float(recording.media_info.get("duration_sec") or 0)
                        ) - start_sec,
                    )
                    media = {
                        "width": crop["height"] if rotated else crop["width"],
                        "height": crop["width"] if rotated else crop["height"],
                        "fps": fps,
                        "frame_count": (
                            int(round(duration * fps)) if fps > 0 else None
                        ),
                        "duration_sec": round(duration, 6),
                    }
                    checksum = recording.checksum
                    is_virtual = True
                    qc_status = (
                        "warning"
                        if mask_coverage is not None
                        and (mask_coverage < 0.03 or mask_coverage > 0.95)
                        else "inspected"
                    )
                output = PreprocessOutput(
                    run_id=run.id,
                    recording_id=recording.id,
                    name=identity["display_name"],
                    file_path=str(path.resolve()),
                    is_virtual=is_virtual,
                    transformation=transformation,
                    media_info=media,
                    checksum=checksum,
                    qc_status=qc_status,
                )
                self.db.add(output)
                await self.db.flush()
                outputs.append(output)
                if progress_callback:
                    progress_callback(index / len(transformations))
            run.status = "completed"
            recording.status = "preprocessed"
            await self.db.flush()
            await self.db.refresh(run)
            return run, outputs
        except Exception as error:
            run.status = "failed"
            run.error_message = str(error)
            await self.db.flush()
            raise

    async def list_outputs(
        self, project_id: int | None = None, recording_id: int | None = None
    ) -> list[PreprocessOutput]:
        query = (
            select(PreprocessOutput)
            .join(RawRecording, PreprocessOutput.recording_id == RawRecording.id)
            .order_by(PreprocessOutput.id.desc())
        )
        if project_id is not None:
            query = query.where(RawRecording.project_id == project_id)
        if recording_id is not None:
            query = query.where(PreprocessOutput.recording_id == recording_id)
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def assign(
        self, request: AssetAssignmentCreate, assigned_by: int | None = None
    ) -> AssetAssignment:
        output = await self.db.get(PreprocessOutput, request.output_id)
        experiment = await self.db.get(Experiment, request.experiment_id)
        if output is None or experiment is None:
            raise ValueError("预处理产物或实验不存在")
        recording = await self.db.get(RawRecording, output.recording_id)
        if recording is None:
            raise ValueError("预处理产物缺少原始录像")

        mouse = None
        if request.mouse_id is not None:
            mouse = await self.db.get(Mouse, request.mouse_id)
            if mouse is None or mouse.project_id != experiment.project_id:
                raise ValueError("小鼠不属于该项目")
            membership = await self.db.execute(
                select(ExperimentMouse).where(
                    ExperimentMouse.experiment_id == experiment.id,
                    ExperimentMouse.mouse_id == mouse.id,
                )
            )
            membership_record = membership.scalar_one_or_none()
            if membership_record is None:
                raise ValueError("分配的小鼠尚未加入该实验")
            membership_record.status = "imported"
        if mouse is None:
            raise ValueError("正式观测单元必须分配到具体小鼠")

        slot_key = (
            request.slot_key
            or request.phase
            or ObservationService.contract(experiment.paradigm)["slots"][0]["key"]
        )
        trial_number = request.trial_number or (
            int(request.trial) if str(request.trial).isdigit() else None
        )
        observation = await ObservationService(self.db).assign(
            experiment=experiment,
            mouse=mouse,
            slot_key=slot_key,
            role=request.role,
            source_kind="preprocessing",
            source_ref=str(output.id),
            preprocess_output_id=output.id,
            assigned_by=assigned_by,
            session_number=request.session_number,
            trial_number=trial_number,
            assignment_note=request.assignment_note,
            metadata={
                "output_name": output.name,
                "transformation": output.transformation or {},
            },
        )

        assignment = AssetAssignment(
            output_id=output.id,
            experiment_id=experiment.id,
            mouse_id=request.mouse_id,
            experiment_record_id=membership_record.id,
            observation_unit_id=observation.id,
            slot_key=slot_key,
            session_number=request.session_number,
            trial_number=trial_number,
            assigned_by=assigned_by,
            assignment_note=request.assignment_note,
            role=request.role,
            phase=slot_key,
            trial=str(trial_number or request.trial or ""),
            status="assigned_virtual" if output.is_virtual else "assigned",
        )
        self.db.add(assignment)
        file_record = ExperimentFile(
            experiment_id=experiment.id,
            mouse_id=request.mouse_id,
            file_type="video_virtual" if output.is_virtual else "video",
            file_path=output.file_path,
            file_size=(
                Path(output.file_path).stat().st_size
                if Path(output.file_path).is_file() else 0
            ),
        )
        self.db.add(file_record)
        mask_path = (output.transformation or {}).get("mask_path")
        if mask_path and Path(mask_path).is_file():
            self.db.add(ExperimentFile(
                experiment_id=experiment.id,
                mouse_id=request.mouse_id,
                file_type="tracking_mask",
                file_path=mask_path,
                file_size=Path(mask_path).stat().st_size,
            ))
        if experiment.status == "pending":
            experiment.status = "imported"
        await self.db.flush()
        WorkflowService(self.store).register_preprocessed_asset(
            experiment.id,
            experiment.project_id,
            experiment.paradigm,
            output_id=output.id,
            source_path=str(self.recording_path(recording)),
            stored_path=output.file_path,
            file_name=Path(output.file_path).name,
            subject_label=mouse.mouse_id if mouse is not None else output.name,
            mouse_id=request.mouse_id,
            phase=slot_key,
            trial=str(trial_number or request.trial or ""),
            role=request.role,
            is_virtual=output.is_virtual,
            transformation=output.transformation or {},
            media_info=output.media_info or {},
            qc_status=output.qc_status,
        )
        return assignment

    async def delete_assignment(self, assignment_id: int) -> bool:
        assignment = await self.db.get(AssetAssignment, assignment_id)
        if assignment is None:
            return False
        output = await self.db.get(PreprocessOutput, assignment.output_id)
        if assignment.observation_unit_id is not None:
            await ObservationService(self.db).delete_unit(
                assignment.observation_unit_id
            )
        if output is not None:
            await self.db.execute(
                delete(ExperimentFile).where(
                    ExperimentFile.experiment_id == assignment.experiment_id,
                    ExperimentFile.mouse_id == assignment.mouse_id,
                    ExperimentFile.file_path == output.file_path,
                )
            )
        experiment = await self.db.get(Experiment, assignment.experiment_id)
        if experiment is not None:
            WorkflowService(self.store).unregister_preprocessed_asset(
                experiment.id,
                experiment.project_id,
                experiment.paradigm,
                assignment.output_id,
                assignment.mouse_id,
            )
        await self.db.delete(assignment)
        await self.db.flush()
        return True

    async def list_assignments(
        self, experiment_id: int | None = None
    ) -> list[AssetAssignment]:
        query = select(AssetAssignment).order_by(AssetAssignment.id.desc())
        if experiment_id is not None:
            query = query.where(AssetAssignment.experiment_id == experiment_id)
        result = await self.db.execute(query)
        return list(result.scalars().all())
