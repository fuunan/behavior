"""视频可读性、媒体元数据和技术预览边界。"""
from __future__ import annotations

import asyncio
from typing import Any

from backend.app.models.preprocessing import RawRecording
from backend.app.services.preprocessing_support import (
    PreprocessingContext, PreviewGenerationError, _frame_at,
    _preview_frame, _scan_preview,
)


class MediaInspectionService:
    """只读取媒体并生成检查/预览结果，不写入实验语义。"""

    def __init__(
        self,
        context: PreprocessingContext,
        raw_media,
    ):
        self.context = context
        self.db = context.db
        self.raw_media = raw_media
    async def preview_frame(self, recording_id: int) -> bytes:
        recording = await self.db.get(RawRecording, recording_id)
        if recording is None:
            raise ValueError("原始录像不存在")
        path = self.raw_media.recording_path(recording)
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
        path = self.raw_media.recording_path(recording)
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
        path = self.raw_media.recording_path(recording)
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
