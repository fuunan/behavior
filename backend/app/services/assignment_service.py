"""用户确认的技术子单元到逐鼠输入槽位分配边界。"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import delete, select

from backend.app.models.experiment import (
    Experiment, ExperimentFile, ExperimentMouse,
)
from backend.app.models.mouse import Mouse
from backend.app.models.preprocessing import (
    AssetAssignment, PreprocessOutput, RawRecording,
)
from backend.app.schemas.preprocessing import AssetAssignmentCreate
from backend.app.services.observation_service import ObservationService
from backend.app.services.preprocessing_support import PreprocessingContext
from backend.app.services.workflow_service import WorkflowService


class AssignmentService:
    """写入正式 ObservationUnit/兼容分配记录并维护独立删除。"""

    def __init__(
        self,
        context: PreprocessingContext,
        raw_media,
    ):
        self.context = context
        self.db = context.db
        self.store = context.store
        self.raw_media = raw_media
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

        from backend.app.services.media_resolution_service import AssignedMediaResolver

        media_resolver = AssignedMediaResolver(
            self.db, self.store, str(self.context.raw_library_root)
        )
        resolved_path, _, _ = await media_resolver.resolve_preprocess_path(
            output, label=output.name
        )
        resolved_mask = await media_resolver.resolve_preprocess_mask(
            output, label=output.name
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
            file_path=str(resolved_path),
            file_size=resolved_path.stat().st_size,
        )
        self.db.add(file_record)
        if resolved_mask is not None:
            self.db.add(ExperimentFile(
                experiment_id=experiment.id,
                mouse_id=request.mouse_id,
                file_type="tracking_mask",
                file_path=str(resolved_mask),
                file_size=resolved_mask.stat().st_size,
            ))
        if experiment.status == "pending":
            experiment.status = "imported"
        await self.db.flush()
        WorkflowService(self.store).register_preprocessed_asset(
            experiment.id,
            experiment.project_id,
            experiment.paradigm,
            output_id=output.id,
            source_path=str(self.raw_media.recording_path(recording)),
            stored_path=str(resolved_path),
            file_name=resolved_path.name,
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
