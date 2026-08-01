"""预处理计划执行与技术子单元生成边界。"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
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
from backend.app.services.artifact_registry_service import ArtifactRegistryService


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

        registry = ArtifactRegistryService(self.db, self.store)
        artifact_prefix: str | None = None
        artifact_dir: Path | None = None
        work_paths: set[Path] = set()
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
                mask_work_path = None
                if recipe.materialize or transformation.get("activity_mask"):
                    if artifact_dir is None:
                        artifact_prefix = (
                            f"preprocessing/{recording.id}/{uuid4().hex}"
                        )
                        artifact_dir = self.store.ensure_dir(artifact_prefix)
                if transformation.get("activity_mask"):
                    assert artifact_dir is not None
                    mask, mask_coverage = await asyncio.to_thread(
                        _transformed_activity_mask,
                        transformation,
                        recording.media_info,
                    )
                    mask_work_path = (
                        artifact_dir / f".{technical_name}__mask.work.png"
                    )
                    work_paths.add(mask_work_path)
                    if not imwrite_cn(str(mask_work_path), mask):
                        raise ValueError("无法保存活动区域掩膜")
                    transformation["mask_path"] = str(mask_work_path)
                    transformation["mask_coverage"] = round(mask_coverage, 6)
                if recipe.materialize:
                    assert artifact_dir is not None
                    work_video_path = artifact_dir / f".{technical_name}.work.mp4"
                    work_paths.add(work_video_path)

                    def report_frames(
                        completed: int,
                        total: int,
                        output_index: int = index,
                    ) -> None:
                        if progress_callback:
                            progress_callback(min(
                                1.0,
                                (output_index - 1 + completed / max(total, 1))
                                / len(transformations),
                            ))

                    media = await asyncio.to_thread(
                        _materialize_video,
                        source,
                        work_video_path,
                        transformation,
                        recording.media_info,
                        report_frames,
                    )
                    path = work_video_path
                    checksum = await asyncio.to_thread(_sha256, path)
                    is_virtual = False
                    qc_status = "warning" if mask_coverage is not None and (
                        mask_coverage < 0.03 or mask_coverage > 0.95
                    ) else "passed"
                else:
                    path = source
                    crop = transformation["crop"]
                    rotated = int(transformation.get("rotate") or 0) in (90, 270)
                    fps = float(recording.media_info.get("fps") or 0)
                    start_sec = float(transformation.get("start_sec") or 0)
                    end_sec = transformation.get("end_sec")
                    duration = max(0.0, (
                        float(end_sec) if end_sec is not None else float(
                            recording.media_info.get("duration_sec") or 0
                        )
                    ) - start_sec)
                    media = {
                        "width": crop["height"] if rotated else crop["width"],
                        "height": crop["width"] if rotated else crop["height"],
                        "fps": fps,
                        "frame_count": int(round(duration * fps)) if fps > 0 else None,
                        "duration_sec": round(duration, 6),
                    }
                    checksum = recording.checksum
                    is_virtual = True
                    qc_status = "warning" if mask_coverage is not None and (
                        mask_coverage < 0.03 or mask_coverage > 0.95
                    ) else "inspected"
                output = PreprocessOutput(
                    run_id=run.id, recording_id=recording.id,
                    name=identity["display_name"], file_path=str(path.resolve()),
                    is_virtual=is_virtual, transformation=transformation,
                    media_info=media, checksum=checksum, qc_status=qc_status,
                )
                self.db.add(output)
                await self.db.flush()
                provenance = {
                    "schema": "behaviorapp.preprocess-artifact/1.0",
                    "recording_id": recording.id,
                    "run_id": run.id,
                    "output_id": output.id,
                    "identity": identity,
                }
                video_artifact = None
                if not is_virtual:
                    assert artifact_prefix is not None
                    video = await registry.stage_publication(
                        path, f"{artifact_prefix}/{technical_name}.mp4",
                        artifact_type="preprocessed_video",
                        schema_name="behaviorapp.preprocessed-video",
                        schema_version="1.0",
                        binding={"preprocess_output_id": output.id},
                        project_id=recording.project_id,
                        parameters_json={"transformation": {
                            key: value for key, value in transformation.items()
                            if key != "mask_path"
                        }},
                        provenance_json=provenance,
                        move_source=True,
                    )
                    work_paths.discard(path)
                    video_artifact = video.artifact
                    output.file_path = str(video.token.final_path)
                    output.checksum = video.artifact.sha256
                if mask_work_path is not None:
                    assert artifact_prefix is not None
                    mask = await registry.stage_publication(
                        mask_work_path,
                        f"{artifact_prefix}/{technical_name}__mask.png",
                        artifact_type="activity_mask",
                        schema_name="behaviorapp.activity-mask",
                        schema_version="1.0",
                        binding={"preprocess_output_id": output.id},
                        lineage=(
                            [(video_artifact.id, "mask_of")]
                            if video_artifact is not None else None
                        ),
                        project_id=recording.project_id,
                        parameters_json={"activity_mask": transformation["activity_mask"]},
                        provenance_json=provenance,
                        move_source=True,
                    )
                    work_paths.discard(mask_work_path)
                    transformation = {
                        **transformation,
                        "mask_path": str(mask.token.final_path),
                    }
                    output.transformation = transformation
                outputs.append(output)
                if progress_callback:
                    progress_callback(index / len(transformations))
            run.status = "completed"
            recording.status = "preprocessed"
            await self.db.flush()
            await self.db.refresh(run)
            await registry.commit()
            return run, outputs
        except Exception as error:
            try:
                await registry.rollback()
            finally:
                # This run owns only its UUID leaf.  Never recurse into the
                # recording directory or remove a non-empty path.
                if artifact_prefix is not None:
                    for work_path in work_paths:
                        if (
                            artifact_dir is not None
                            and work_path.parent == artifact_dir
                            and work_path.is_file()
                        ):
                            work_path.unlink()
                    try:
                        (artifact_dir or self.store.root / artifact_prefix).rmdir()
                    except (FileNotFoundError, OSError):
                        pass
            raise
