"""预处理产物登记、查询、预览与溯源目录边界。"""
from __future__ import annotations

import asyncio
from typing import Any

import cv2
from sqlalchemy import select

from backend.app.models.experiment import (
    Experiment, ExperimentMouse,
)
from backend.app.models.mouse import Mouse
from backend.app.models.preprocessing import (
    AssetAssignment, PreprocessOutput, RawRecording,
)
from backend.app.pipeline.file_utils import imread_cn
from backend.app.services.preprocessing_support import (
    PreprocessingContext, _clamp_crop,
)


class PreprocessCatalogService:
    """读取技术子单元及其来源，不建立正式实验分配。"""

    def __init__(
        self,
        context: PreprocessingContext,
        raw_media,
    ):
        self.context = context
        self.db = context.db
        self.raw_media = raw_media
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

    async def preview_output_frame(self, output_id: int) -> bytes:
        output = await self.db.get(PreprocessOutput, output_id)
        if output is None:
            raise ValueError("预处理产物不存在")
        recording = await self.db.get(RawRecording, output.recording_id)
        if recording is None:
            raise ValueError("原始录像不存在")

        def render() -> bytes:
            transform = output.transformation or {}
            source = self.raw_media.recording_path(recording)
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
