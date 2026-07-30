"""预处理计划执行与技术子单元生成边界。"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Callable
from uuid import uuid4

from backend.app.models.preprocessing import (
    PreprocessOutput, PreprocessRecipe, PreprocessRun, RawRecording,
)
from backend.app.schemas.preprocessing import PreprocessOperation
from backend.app.pipeline.file_utils import imwrite_cn
from backend.app.services.preprocessing_support import (
    PreprocessingContext, _materialize_video, _operation_outputs,
    _sha256, _subunit_identity, _transformed_activity_mask,
)


class PreprocessExecutionService:
    """执行已保存配方；不负责实验分配或采集语义。"""

    def __init__(
        self,
        context: PreprocessingContext,
        raw_media,
    ):
        self.context = context
        self.db = context.db
        self.store = context.store
        self.raw_media = raw_media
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
            source = self.raw_media.recording_path(recording)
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
