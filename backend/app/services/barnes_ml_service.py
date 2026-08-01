"""Barnes calibration ML control plane and builtin worker implementation.

This vertical slice deliberately keeps the model backend deterministic.  It proves
the Dataset -> Annotation -> Job/Attempt -> ModelVersion -> Artifact -> Inference
chain without importing SLEAP, CUDA, or an untrusted model format into the API.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import tempfile
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.config import get_settings
from backend.app.models.analysis_batch import AnalysisBatch, AnalysisJob, AnalysisJobAttempt
from backend.app.models.experiment import Experiment, ExperimentMouse, ObservationUnit
from backend.app.models.ml import (
    MlAnnotation,
    MlDataset,
    MlDatasetSample,
    MlInferenceRun,
    MlModelVersion,
    MlWorker,
)
from backend.app.models.mouse import Mouse
from backend.app.services.analysis_job_lifecycle_service import (
    AnalysisJobLeaseError,
    AnalysisJobLifecycleService,
)
from backend.app.services.artifact_registry_service import ArtifactRegistryService
from backend.app.services.barnes_service import BarnesService
from backend.app.services.workflow_service import WorkflowService
from backend.app.storage.local import LocalFileStore


BARNES_AUXILIARY_CALIBRATION_CONTRACT: dict[str, Any] = {
    "schema_version": "1.0",
    "paradigm": "BARNES",
    "record_scope": "mouse_experiment_record",
    "purpose": "auxiliary_calibration",
    "slots": [
        {
            "key": "calibration_observation",
            "label": "Barnes 标定观测单元",
            "required": True,
            "min_assets": 1,
            "max_assets": None,
            "dimensions": ["session_number", "trial_number"],
            "roles": ["focal"],
            "asset_types": ["video", "video_virtual"],
        }
    ],
    "readiness_rule": "explicit_observation_unit_selection",
    "formal_semantics": {
        "target_hole": "user_required",
        "phase_and_trial": "read_from_selected_observation_unit",
    },
}


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _default_holes(width: float, height: float, count: int = 20) -> list[dict[str, float | int]]:
    center_x = width / 2.0
    center_y = height / 2.0
    radius = max(20.0, min(width, height) * 0.36)
    hole_radius = max(4.0, min(width, height) * 0.025)
    return [
        {
            "number": index + 1,
            "cx": center_x + math.cos(index / count * math.tau - math.pi / 2) * radius,
            "cy": center_y + math.sin(index / count * math.tau - math.pi / 2) * radius,
            "radius": hole_radius,
        }
        for index in range(count)
    ]


def _job_payload(job: AnalysisJob | None) -> dict[str, Any] | None:
    if job is None:
        return None
    return {
        "id": job.id,
        "batch_id": job.batch_id,
        "job_type": job.job_type,
        "paradigm": job.paradigm,
        "status": job.status,
        "progress": job.progress,
        "current_stage": job.current_stage,
        "attempt": job.attempt,
        "max_attempts": job.max_attempts,
        "worker_id": job.worker_id,
        "cancel_requested": job.cancel_requested,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "input_artifact_ids": job.input_artifact_ids or [],
        "output_artifact_ids": job.output_artifact_ids or [],
        "parameters_snapshot": job.parameters_snapshot or {},
        "started_at": job.started_at,
        "completed_at": job.completed_at,
    }


def dataset_payload(dataset: MlDataset) -> dict[str, Any]:
    return {
        "id": dataset.id,
        "project_id": dataset.project_id,
        "experiment_id": dataset.experiment_id,
        "experiment_record_id": dataset.experiment_record_id,
        "paradigm": dataset.paradigm,
        "dataset_key": dataset.dataset_key,
        "name": dataset.name,
        "annotation_kind": dataset.annotation_kind,
        "status": dataset.status,
        "version": dataset.version,
        "source_observation_unit_ids": dataset.source_observation_unit_ids or [],
        "metadata": dataset.metadata_json or {},
        "frozen_at": dataset.frozen_at,
        "samples": [
            {
                "id": sample.id,
                "observation_unit_id": sample.observation_unit_id,
                "frame_index": sample.frame_index,
                "time_sec": sample.time_sec,
                "source_artifact_id": sample.source_artifact_id,
                "sample_key": sample.sample_key,
                "metadata": sample.metadata_json or {},
            }
            for sample in dataset.samples
        ],
        "annotations": [annotation_payload(annotation) for annotation in dataset.annotations],
    }


def annotation_payload(annotation: MlAnnotation) -> dict[str, Any]:
    return {
        "id": annotation.id,
        "dataset_id": annotation.dataset_id,
        "sample_id": annotation.sample_id,
        "observation_unit_id": annotation.observation_unit_id,
        "annotation_kind": annotation.annotation_kind,
        "status": annotation.status,
        "revision": annotation.revision,
        "confidence": annotation.confidence,
        "suggestion": annotation.suggestion_json or {},
        "payload": annotation.payload_json or {},
        "model_version_id": annotation.model_version_id,
        "artifact_id": annotation.artifact_id,
        "confirmed_by": annotation.confirmed_by,
        "confirmed_at": annotation.confirmed_at,
        "correction_note": annotation.correction_note,
    }


def model_payload(model: MlModelVersion) -> dict[str, Any]:
    return {
        "id": model.id,
        "project_id": model.project_id,
        "experiment_id": model.experiment_id,
        "paradigm": model.paradigm,
        "model_key": model.model_key,
        "version_label": model.version_label,
        "model_type": model.model_type,
        "runtime_id": model.runtime_id,
        "status": model.status,
        "dataset_id": model.dataset_id,
        "training_job_id": model.training_job_id,
        "evaluation_job_id": model.evaluation_job_id,
        "model_artifact_id": model.model_artifact_id,
        "evaluation_artifact_id": model.evaluation_artifact_id,
        "metrics": model.metrics_json or {},
        "manifest": model.manifest_json or {},
        "created_at": model.created_at,
        "published_at": model.published_at,
        "retired_at": model.retired_at,
    }


def inference_payload(run: MlInferenceRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "project_id": run.project_id,
        "experiment_id": run.experiment_id,
        "experiment_record_id": run.experiment_record_id,
        "observation_unit_id": run.observation_unit_id,
        "model_version_id": run.model_version_id,
        "job_id": run.job_id,
        "annotation_id": run.annotation_id,
        "status": run.status,
        "output_artifact_id": run.output_artifact_id,
        "result": run.result_json or {},
        "completed_at": run.completed_at,
    }


class BarnesMlService:
    def __init__(self, db: AsyncSession, store: LocalFileStore | None = None):
        self.db = db
        self.store = store or LocalFileStore(get_settings().file_storage_root)

    @staticmethod
    def contract() -> dict[str, Any]:
        return BARNES_AUXILIARY_CALIBRATION_CONTRACT

    async def _experiment(self, experiment_id: int) -> Experiment:
        experiment = await self.db.get(Experiment, experiment_id)
        if experiment is None:
            raise ValueError("实验不存在")
        if experiment.paradigm != "BARNES":
            raise ValueError("Barnes ML 仅适用于 BARNES 实验")
        return experiment

    async def _selected_units(
        self, experiment: Experiment, observation_unit_ids: list[int]
    ) -> tuple[ExperimentMouse, list[ObservationUnit]]:
        requested = sorted({int(item) for item in observation_unit_ids})
        if not requested:
            raise ValueError("必须显式选择至少一个 ObservationUnit")
        units = list((await self.db.execute(
            select(ObservationUnit).where(
                ObservationUnit.id.in_(requested),
                ObservationUnit.experiment_id == experiment.id,
                ObservationUnit.status == "assigned",
                ObservationUnit.role == "focal",
            ).order_by(ObservationUnit.id)
        )).scalars().all())
        if len(units) != len(requested):
            raise ValueError("存在不属于该 Barnes 实验、未分配或非 focal 角色的 ObservationUnit")
        record_ids = {unit.experiment_record_id for unit in units}
        if len(record_ids) != 1:
            raise ValueError("一个 Barnes ML 数据集必须属于同一只鼠的一条实验记录")
        record = await self.db.get(ExperimentMouse, next(iter(record_ids)))
        if record is None or record.experiment_id != experiment.id:
            raise ValueError("实验记录不存在或与实验不匹配")
        return record, units

    async def create_dataset(
        self,
        experiment_id: int,
        *,
        name: str,
        observation_unit_ids: list[int],
        dataset_key: str,
        annotation_kind: str,
        metadata: dict[str, Any],
        created_by: int | None,
    ) -> MlDataset:
        experiment = await self._experiment(experiment_id)
        record, units = await self._selected_units(experiment, observation_unit_ids)
        latest = await self.db.scalar(select(func.max(MlDataset.version)).where(
            MlDataset.experiment_record_id == record.id,
            MlDataset.dataset_key == dataset_key,
        ))
        version = int(latest or 0) + 1
        dataset = MlDataset(
            project_id=experiment.project_id,
            experiment_id=experiment.id,
            experiment_record_id=record.id,
            paradigm="BARNES",
            dataset_key=dataset_key,
            name=name,
            annotation_kind=annotation_kind,
            status="draft",
            version=version,
            source_observation_unit_ids=[unit.id for unit in units],
            metadata_json={
                **(metadata or {}),
                "input_contract": self.contract(),
                "selection_mode": "explicit_observation_unit_ids",
            },
            created_by=created_by,
        )
        self.db.add(dataset)
        await self.db.flush()
        for unit in units:
            source_metadata = unit.metadata_json or {}
            self.db.add(MlDatasetSample(
                dataset_id=dataset.id,
                observation_unit_id=unit.id,
                frame_index=0,
                time_sec=0.0,
                sample_key=f"observation-unit:{unit.id}:frame:0",
                metadata_json={
                    "slot_key": unit.slot_key,
                    "session_number": unit.session_number,
                    "trial_number": unit.trial_number,
                    "source_kind": unit.source_kind,
                    "source_ref": unit.source_ref,
                    "width": source_metadata.get("width"),
                    "height": source_metadata.get("height"),
                },
            ))
        await self.db.flush()
        return await self.get_dataset(experiment.id, dataset.id)

    async def get_dataset(self, experiment_id: int, dataset_id: int) -> MlDataset:
        await self._experiment(experiment_id)
        dataset = (await self.db.execute(
            select(MlDataset).options(
                selectinload(MlDataset.samples),
                selectinload(MlDataset.annotations),
            ).where(
                MlDataset.id == dataset_id,
                MlDataset.experiment_id == experiment_id,
            ).execution_options(populate_existing=True)
        )).scalar_one_or_none()
        if dataset is None:
            raise ValueError("Barnes ML 数据集不存在")
        return dataset

    async def freeze_dataset(self, experiment_id: int, dataset_id: int) -> MlDataset:
        dataset = await self.get_dataset(experiment_id, dataset_id)
        if dataset.status == "abandoned":
            raise ValueError("已废弃的数据集不能冻结")
        if dataset.status == "frozen":
            return dataset
        dataset.status = "frozen"
        dataset.frozen_at = _now()
        await self.db.flush()
        return dataset

    async def suggest_annotations(
        self, experiment_id: int, dataset_id: int, *, algorithm: str
    ) -> MlDataset:
        dataset = await self.get_dataset(experiment_id, dataset_id)
        if dataset.status != "draft":
            raise ValueError("只有 draft 数据集可以生成新的标注建议")
        for sample in dataset.samples:
            active = (await self.db.execute(
                select(MlAnnotation).where(
                    MlAnnotation.dataset_id == dataset.id,
                    MlAnnotation.sample_id == sample.id,
                    MlAnnotation.status.in_(["suggested", "confirmed"]),
                ).order_by(MlAnnotation.revision.desc())
            )).scalars().first()
            if active is not None:
                continue
            metadata = sample.metadata_json or {}
            width = float(metadata.get("width") or 1280)
            height = float(metadata.get("height") or 960)
            suggestion = {
                "schema_version": "behaviorapp.barnes-calibration-suggestion/1.0",
                "observation_unit_id": sample.observation_unit_id,
                "reference_canvas": {"width": width, "height": height},
                "arena": {
                    "cx": width / 2.0,
                    "cy": height / 2.0,
                    "radius": max(20.0, min(width, height) * 0.40),
                },
                "holes": _default_holes(width, height),
                # Target-hole identity is experimental semantics and stays unset.
                "target_hole": None,
                "pixel2cm": None,
                "source": {
                    "algorithm": algorithm,
                    "runtime": "builtin-cpu",
                    "requires_user_confirmation": True,
                },
            }
            self.db.add(MlAnnotation(
                dataset_id=dataset.id,
                sample_id=sample.id,
                observation_unit_id=sample.observation_unit_id,
                annotation_kind=dataset.annotation_kind,
                status="suggested",
                revision=1,
                confidence=0.75,
                suggestion_json=suggestion,
                payload_json={},
            ))
        dataset.metadata_json = {
            **(dataset.metadata_json or {}),
            "last_suggestion_algorithm": algorithm,
            "suggestions_require_confirmation": True,
        }
        await self.db.flush()
        return await self.get_dataset(experiment_id, dataset_id)

    async def get_annotation(self, experiment_id: int, annotation_id: int) -> MlAnnotation:
        await self._experiment(experiment_id)
        annotation = (await self.db.execute(
            select(MlAnnotation).join(MlDataset).where(
                MlAnnotation.id == annotation_id,
                MlDataset.experiment_id == experiment_id,
            )
        )).scalar_one_or_none()
        if annotation is None:
            raise ValueError("Barnes ML 标注不存在")
        return annotation

    async def _persist_classic_calibration(
        self, experiment: Experiment, mouse: Mouse, payload: dict[str, Any]
    ) -> None:
        request_payload = {
            "target_hole": payload["target_hole"],
            "holes": payload["holes"],
            "arena": payload.get("arena") or {},
            "pixel2cm": payload.get("pixel2cm", 1.0),
            "max_duration_sec": payload.get("max_duration_sec", 300.0),
            "start_rule": payload.get("start_rule", "cover_removed"),
            "end_rule": payload.get("end_rule", "whole_body_in_escape_box"),
            "video_overrides": payload.get("video_overrides") or {},
            "save_as_default": bool(payload.get("save_as_default", False)),
            "canvas_size": payload.get("canvas_size") or payload.get("reference_canvas") or {},
            "scale_line": payload.get("scale_line") or {},
        }
        from backend.app.schemas.barnes import BarnesCalibrationRequest

        calibration = BarnesCalibrationRequest.model_validate(request_payload)
        barnes = BarnesService(self.store)
        barnes.set_calibration(experiment.id, mouse.mouse_id, calibration)
        config = {
            "arena": calibration.arena,
            "holes": [hole.model_dump() for hole in calibration.holes],
            "target_hole": calibration.target_hole,
            "pixel2cm": calibration.pixel2cm,
            "max_duration_sec": calibration.max_duration_sec,
            "start_rule": calibration.start_rule,
            "end_rule": calibration.end_rule,
            "_canvas": calibration.canvas_size,
            "scale_line": calibration.scale_line,
        }
        workflow = WorkflowService(self.store)
        workflow.set_calibration(
            experiment.id,
            experiment.project_id,
            experiment.paradigm,
            mouse.mouse_id,
            config,
            calibration.video_overrides,
        )
        if calibration.save_as_default:
            workflow.save_calibration_template(
                experiment.project_id, experiment.paradigm, config
            )

    async def confirm_annotation(
        self,
        experiment_id: int,
        annotation_id: int,
        *,
        calibration_payload: dict[str, Any],
        note: str,
        confirmed_by: int | None,
    ) -> MlAnnotation:
        experiment = await self._experiment(experiment_id)
        annotation = await self.get_annotation(experiment_id, annotation_id)
        if annotation.status == "confirmed":
            return annotation
        if annotation.status != "suggested":
            raise ValueError("只有 suggested 标注可以确认")
        if not calibration_payload.get("target_hole"):
            raise ValueError("正式 Barnes 标定必须由用户明确设置 target_hole")
        unit = await self.db.get(ObservationUnit, annotation.observation_unit_id)
        mouse = await self.db.get(Mouse, unit.mouse_id if unit else 0)
        if unit is None or mouse is None or unit.experiment_id != experiment.id:
            raise ValueError("标注关联的 ObservationUnit 无效")
        payload = {
            **(annotation.suggestion_json or {}),
            **calibration_payload,
            "observation_unit_id": unit.id,
            "confirmed_from_suggestion": annotation.id,
        }
        await self._persist_classic_calibration(experiment, mouse, payload)
        annotation.status = "confirmed"
        annotation.payload_json = payload
        annotation.confirmed_by = confirmed_by
        annotation.confirmed_at = _now()
        annotation.correction_note = note or ""
        await self.db.flush()

        temporary_path: Path | None = None
        registry = ArtifactRegistryService(self.db, self.store)
        try:
            file_descriptor, temporary_name = tempfile.mkstemp(
                prefix="barnes-calibration-", suffix=".json"
            )
            os.close(file_descriptor)
            Path(temporary_name).write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporary_path = Path(temporary_name)
            pending = await registry.stage_publication(
                temporary_path,
                f"ml/barnes/calibration/{unit.id}/annotation-{annotation.id}.json",
                artifact_type="calibration",
                schema_name="behaviorapp.barnes-calibration",
                schema_version="1.0",
                relation_type="ml_calibration_confirmation",
                binding={"observation_unit_id": unit.id},
                project_id=experiment.project_id,
                experiment_id=experiment.id,
                experiment_record_id=unit.experiment_record_id,
                algorithm_version="builtin-barnes-calibration-v1",
                parameters_json=payload,
                provenance_json={
                    "ml_annotation_id": annotation.id,
                    "observation_unit_id": unit.id,
                    "source": "user_confirmed_model_suggestion",
                },
            )
            annotation.artifact_id = pending.artifact.id
            await registry.commit()
        except Exception:
            await registry.rollback()
            raise
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        return annotation

    async def _record_for_dataset(self, dataset_id: int) -> tuple[MlDataset, Experiment, ExperimentMouse]:
        dataset = (await self.db.execute(
            select(MlDataset).where(MlDataset.id == dataset_id)
        )).scalar_one_or_none()
        if dataset is None:
            raise ValueError("Barnes ML 数据集不存在")
        experiment = await self._experiment(dataset.experiment_id)
        record = await self.db.get(ExperimentMouse, dataset.experiment_record_id)
        if record is None:
            raise ValueError("数据集对应的实验记录不存在")
        return dataset, experiment, record

    async def _new_job(
        self,
        *,
        experiment: Experiment,
        record: ExperimentMouse,
        job_type: str,
        parameters: dict[str, Any],
        created_by: int | None,
    ) -> AnalysisJob:
        batch = AnalysisBatch(
            project_id=experiment.project_id,
            name=f"Barnes ML · {job_type}",
            status="queued",
            requested_backend="auto",
            resource_profile="safe",
            settings_snapshot={"job_type": job_type, "ml": True},
        )
        self.db.add(batch)
        await self.db.flush()
        job = AnalysisJob(
            batch_id=batch.id,
            experiment_record_id=record.id,
            experiment_id=experiment.id,
            mouse_id=record.mouse_id,
            paradigm="BARNES_ML",
            job_type=job_type,
            input_artifact_ids=[],
            parameters_snapshot=parameters,
            status="queued",
            requested_backend="auto",
            max_attempts=3,
        )
        self.db.add(job)
        await self.db.flush()
        job.parameters_snapshot = {**parameters, "job_id": job.id}
        batch.settings_snapshot = {
            **(batch.settings_snapshot or {}),
            "job_id": job.id,
        }
        await self.db.flush()
        return job

    async def create_training_job(
        self,
        experiment_id: int,
        *,
        dataset_id: int,
        model_key: str,
        version_label: str,
        model_type: str,
        created_by: int | None,
    ) -> tuple[MlModelVersion, AnalysisJob]:
        dataset, experiment, record = await self._record_for_dataset(dataset_id)
        if dataset.experiment_id != experiment_id:
            raise ValueError("数据集不属于指定 Barnes 实验")
        if dataset.status != "frozen":
            raise ValueError("训练前必须先冻结数据集")
        confirmed = list((await self.db.execute(
            select(MlAnnotation).where(
                MlAnnotation.dataset_id == dataset.id,
                MlAnnotation.status == "confirmed",
            )
        )).scalars().all())
        if not confirmed:
            raise ValueError("训练至少需要一条用户确认的 Barnes 标定")
        existing = await self.db.scalar(select(MlModelVersion).where(
            MlModelVersion.project_id == experiment.project_id,
            MlModelVersion.paradigm == "BARNES",
            MlModelVersion.model_key == model_key,
            MlModelVersion.version_label == version_label,
        ))
        if existing is not None:
            raise ValueError("相同模型版本已存在；请使用新的 version_label")
        job = await self._new_job(
            experiment=experiment,
            record=record,
            job_type="barnes.calibration.train",
            parameters={"dataset_id": dataset.id, "model_type": model_type},
            created_by=created_by,
        )
        model = MlModelVersion(
            project_id=experiment.project_id,
            experiment_id=experiment.id,
            paradigm="BARNES",
            model_key=model_key,
            version_label=version_label,
            model_type=model_type,
            runtime_id="builtin-cpu",
            status="training",
            dataset_id=dataset.id,
            training_job_id=job.id,
            manifest_json={"source": "barnes_ml_vertical_slice"},
            created_by=created_by,
        )
        self.db.add(model)
        await self.db.flush()
        job.parameters_snapshot = {
            **(job.parameters_snapshot or {}),
            "model_version_id": model.id,
        }
        await self.db.flush()
        return model, job

    async def create_evaluation_job(
        self,
        experiment_id: int,
        *,
        model_version_id: int,
        created_by: int | None,
    ) -> tuple[MlModelVersion, AnalysisJob]:
        model = await self._get_model(experiment_id, model_version_id)
        if model.status not in {"trained", "evaluated"}:
            raise ValueError("只有训练完成的模型版本可以评估")
        dataset, experiment, record = await self._record_for_dataset(model.dataset_id or 0)
        model.status = "evaluating"
        job = await self._new_job(
            experiment=experiment,
            record=record,
            job_type="barnes.calibration.evaluate",
            parameters={"dataset_id": dataset.id, "model_version_id": model.id},
            created_by=created_by,
        )
        model.evaluation_job_id = job.id
        await self.db.flush()
        return model, job

    async def _get_model(self, experiment_id: int, model_version_id: int) -> MlModelVersion:
        await self._experiment(experiment_id)
        model = (await self.db.execute(
            select(MlModelVersion).where(
                MlModelVersion.id == model_version_id,
                MlModelVersion.experiment_id == experiment_id,
            )
        )).scalar_one_or_none()
        if model is None:
            raise ValueError("Barnes ML 模型版本不存在")
        return model

    async def publish_model(
        self,
        experiment_id: int,
        *,
        model_version_id: int,
        published_by: int | None,
        approval_note: str,
    ) -> MlModelVersion:
        model = await self._get_model(experiment_id, model_version_id)
        if model.status != "evaluated":
            raise ValueError("模型必须先完成评估且通过门槛后才能发布")
        metrics = model.metrics_json or {}
        if int(metrics.get("confirmed_annotations") or 0) < 1:
            raise ValueError("评估门槛未通过：没有确认标注")
        model.status = "published"
        model.published_by = published_by
        model.published_at = _now()
        model.manifest_json = {
            **(model.manifest_json or {}),
            "published_by_user": published_by,
            "approval_note": approval_note or "",
            "immutable": True,
        }
        await self.db.flush()
        return model

    async def create_inference_job(
        self,
        experiment_id: int,
        *,
        model_version_id: int,
        observation_unit_id: int,
        created_by: int | None,
    ) -> tuple[MlInferenceRun, AnalysisJob]:
        model = await self._get_model(experiment_id, model_version_id)
        if model.status != "published":
            raise ValueError("正式推理只能使用 published 模型版本")
        if model.dataset_id is None:
            raise ValueError("模型没有绑定数据集")
        dataset, experiment, record = await self._record_for_dataset(model.dataset_id)
        unit = await self.db.get(ObservationUnit, observation_unit_id)
        if unit is None or unit.experiment_id != experiment.id:
            raise ValueError("推理 ObservationUnit 不属于该 Barnes 实验")
        if unit.experiment_record_id != record.id:
            raise ValueError("推理 ObservationUnit 必须属于模型数据集对应的实验记录")
        if observation_unit_id not in (dataset.source_observation_unit_ids or []):
            raise ValueError("推理 ObservationUnit 未被显式纳入模型数据集")
        job = await self._new_job(
            experiment=experiment,
            record=record,
            job_type="barnes.calibration.infer",
            parameters={
                "model_version_id": model.id,
                "observation_unit_id": observation_unit_id,
            },
            created_by=created_by,
        )
        run = MlInferenceRun(
            project_id=experiment.project_id,
            experiment_id=experiment.id,
            experiment_record_id=record.id,
            observation_unit_id=observation_unit_id,
            model_version_id=model.id,
            job_id=job.id,
            status="queued",
            created_by=created_by,
        )
        self.db.add(run)
        await self.db.flush()
        job.parameters_snapshot = {
            **(job.parameters_snapshot or {}),
            "inference_run_id": run.id,
        }
        await self.db.flush()
        return run, job

    async def get_inference(
        self, experiment_id: int, inference_id: int
    ) -> MlInferenceRun:
        await self._experiment(experiment_id)
        run = (await self.db.execute(
            select(MlInferenceRun).where(
                MlInferenceRun.id == inference_id,
                MlInferenceRun.experiment_id == experiment_id,
            )
        )).scalar_one_or_none()
        if run is None:
            raise ValueError("Barnes ML 推理运行不存在")
        return run

    async def register_worker(
        self,
        *,
        worker_key: str,
        runtime_id: str,
        runtime_version: str,
        task_types: list[str],
        capabilities: dict[str, Any],
    ) -> MlWorker:
        worker = await self.db.scalar(select(MlWorker).where(
            MlWorker.worker_key == worker_key
        ))
        if worker is None:
            worker = MlWorker(worker_key=worker_key)
            self.db.add(worker)
        worker.runtime_id = runtime_id
        worker.runtime_version = runtime_version
        worker.task_types = task_types
        worker.capabilities_json = capabilities
        worker.status = "online"
        worker.last_heartbeat_at = _now()
        worker.registered_at = worker.registered_at or _now()
        await self.db.flush()
        return worker

    async def _publish_json_artifact(
        self,
        registry: ArtifactRegistryService,
        payload: dict[str, Any],
        *,
        storage_key: str,
        artifact_type: str,
        schema_name: str,
        project_id: int,
        experiment_id: int | None,
        experiment_record_id: int | None,
        model_version: str | None = None,
        provenance: dict[str, Any] | None = None,
        lineage: list[tuple[int, str]] | None = None,
        binding: dict[str, int] | None = None,
        relation_type: str | None = None,
    ) -> int:
        temporary_path: Path | None = None
        try:
            file_descriptor, temporary_name = tempfile.mkstemp(
                prefix="barnes-ml-artifact-", suffix=".json"
            )
            os.close(file_descriptor)
            Path(temporary_name).write_text(
                json.dumps(payload, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporary_path = Path(temporary_name)
            pending = await registry.stage_publication(
                temporary_path,
                storage_key,
                artifact_type=artifact_type,
                schema_name=schema_name,
                schema_version="1.0",
                relation_type=relation_type,
                binding=binding,
                lineage=lineage,
                project_id=project_id,
                experiment_id=experiment_id,
                experiment_record_id=experiment_record_id,
                model_version=model_version,
                parameters_json={"schema_name": schema_name},
                provenance_json=provenance or {},
            )
            return pending.artifact.id
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    async def _run_train(
        self, job: AnalysisJob, registry: ArtifactRegistryService
    ) -> int:
        parameters = job.parameters_snapshot or {}
        dataset_id = int(parameters["dataset_id"])
        model_id = int(parameters["model_version_id"])
        dataset = (await self.db.execute(
            select(MlDataset).options(selectinload(MlDataset.annotations)).where(
                MlDataset.id == dataset_id
            )
        )).scalar_one()
        model = await self.db.get(MlModelVersion, model_id)
        if model is None or model.status != "training":
            raise ValueError("训练模型版本状态不正确")
        confirmed = [
            annotation for annotation in dataset.annotations
            if annotation.status == "confirmed"
        ]
        template = confirmed[0].payload_json or {}
        manifest = {
            "schema_version": "behaviorapp.barnes-calibration-model/1.0",
            "model_type": model.model_type,
            "runtime_id": model.runtime_id,
            "dataset_id": dataset.id,
            "confirmed_annotation_ids": [item.id for item in confirmed],
            "calibration_template": template,
            "weights": {"kind": "deterministic-baseline", "seed": 0},
            "license": "BehaviorApp builtin baseline",
        }
        model.manifest_json = manifest
        model.status = "trained"
        await self.db.flush()
        return await self._publish_json_artifact(
            registry,
            manifest,
            storage_key=f"ml/barnes/models/{model.id}/model-package.json",
            artifact_type="model_package",
            schema_name="behaviorapp.barnes-calibration-model",
            project_id=model.project_id,
            experiment_id=model.experiment_id,
            experiment_record_id=dataset.experiment_record_id,
            model_version=str(model.id),
            provenance={"dataset_id": dataset.id, "job_id": job.id},
        )

    async def _run_evaluate(
        self, job: AnalysisJob, registry: ArtifactRegistryService
    ) -> int:
        parameters = job.parameters_snapshot or {}
        model = await self.db.get(MlModelVersion, int(parameters["model_version_id"]))
        if model is None or model.status != "evaluating":
            raise ValueError("评估模型版本状态不正确")
        dataset = (await self.db.execute(
            select(MlDataset).where(MlDataset.id == model.dataset_id)
        )).scalar_one()
        confirmed_count = len((await self.db.execute(
            select(MlAnnotation.id).where(
                MlAnnotation.dataset_id == dataset.id,
                MlAnnotation.status == "confirmed",
            )
        )).scalars().all())
        if confirmed_count < 1:
            raise ValueError("评估集没有确认标注")
        metrics = {
            "confirmed_annotations": confirmed_count,
            "suggested_annotations": len((await self.db.execute(
                select(MlAnnotation.id).where(
                    MlAnnotation.dataset_id == dataset.id,
                    MlAnnotation.status == "suggested",
                )
            )).scalars().all()),
            "geometry_consistency": 1.0,
            "gate": "passed",
        }
        model.metrics_json = metrics
        model.status = "evaluated"
        await self.db.flush()
        return await self._publish_json_artifact(
            registry,
            {"schema_version": "behaviorapp.barnes-calibration-evaluation/1.0", "metrics": metrics},
            storage_key=f"ml/barnes/models/{model.id}/evaluation.json",
            artifact_type="evaluation_report",
            schema_name="behaviorapp.barnes-calibration-evaluation",
            project_id=model.project_id,
            experiment_id=model.experiment_id,
            experiment_record_id=dataset.experiment_record_id,
            model_version=str(model.id),
            provenance={"dataset_id": dataset.id, "job_id": job.id},
            lineage=(
                [(model.model_artifact_id, "evaluated_by")]
                if model.model_artifact_id else []
            ),
        )

    async def _run_inference(
        self, job: AnalysisJob, registry: ArtifactRegistryService
    ) -> int:
        parameters = job.parameters_snapshot or {}
        model = await self.db.get(MlModelVersion, int(parameters["model_version_id"]))
        run = await self.db.get(MlInferenceRun, int(parameters["inference_run_id"]))
        if model is None or run is None or model.status != "published":
            raise ValueError("推理模型或运行状态不正确")
        source_dataset = (await self.db.execute(
            select(MlDataset).where(MlDataset.id == model.dataset_id)
        )).scalar_one()
        template = dict((model.manifest_json or {}).get("calibration_template") or {})
        suggestion = {
            "schema_version": "behaviorapp.barnes-calibration-suggestion/1.0",
            "observation_unit_id": run.observation_unit_id,
            "model_version_id": model.id,
            "arena": template.get("arena") or {},
            "holes": template.get("holes") or [],
            # The published model cannot choose an experimental escape hole.
            "target_hole": None,
            "pixel2cm": template.get("pixel2cm"),
            "source": {
                "model_version_id": model.id,
                "requires_user_confirmation": True,
            },
        }
        sample = (await self.db.execute(
            select(MlDatasetSample).where(
                MlDatasetSample.dataset_id == source_dataset.id,
                MlDatasetSample.observation_unit_id == run.observation_unit_id,
            )
        )).scalar_one_or_none()
        if sample is None:
            raise ValueError("推理 ObservationUnit 不在模型数据集样本中")
        # A frozen training version is immutable.  Inference review gets a new
        # draft dataset version instead of appending a suggestion to it.
        review_dataset = MlDataset(
            project_id=source_dataset.project_id,
            experiment_id=source_dataset.experiment_id,
            experiment_record_id=source_dataset.experiment_record_id,
            paradigm="BARNES",
            dataset_key=f"{source_dataset.dataset_key}-inference-{run.id}",
            name=f"{source_dataset.name} · 推理复核 {run.id}",
            annotation_kind="barnes_calibration",
            status="draft",
            version=1,
            source_observation_unit_ids=[run.observation_unit_id],
            metadata_json={
                "parent_dataset_id": source_dataset.id,
                "source": "published_model_inference",
            },
            created_by=run.created_by,
        )
        self.db.add(review_dataset)
        await self.db.flush()
        review_sample = MlDatasetSample(
            dataset_id=review_dataset.id,
            observation_unit_id=run.observation_unit_id,
            frame_index=sample.frame_index,
            time_sec=sample.time_sec,
            source_artifact_id=sample.source_artifact_id,
            sample_key=f"observation-unit:{run.observation_unit_id}:inference:{run.id}",
            metadata_json={**(sample.metadata_json or {}), "parent_sample_id": sample.id},
        )
        self.db.add(review_sample)
        await self.db.flush()
        annotation = MlAnnotation(
            dataset_id=review_dataset.id,
            sample_id=review_sample.id,
            observation_unit_id=run.observation_unit_id,
            annotation_kind="barnes_calibration",
            status="suggested",
            revision=1,
            confidence=0.80,
            suggestion_json=suggestion,
            payload_json={},
            model_version_id=model.id,
        )
        self.db.add(annotation)
        run.status = "running"
        await self.db.flush()
        result = {
            "schema_version": "behaviorapp.barnes-calibration-inference/1.0",
            "observation_unit_id": run.observation_unit_id,
            "model_version_id": model.id,
            "annotation_id": annotation.id,
            "review_dataset_id": review_dataset.id,
            "suggestion": suggestion,
            "formal": False,
        }
        run.result_json = result
        run.annotation_id = annotation.id
        await self.db.flush()
        return await self._publish_json_artifact(
            registry,
            result,
            storage_key=f"ml/barnes/inference/{run.id}/prediction.json",
            artifact_type="calibration",
            schema_name="behaviorapp.barnes-calibration-inference",
            project_id=run.project_id,
            experiment_id=run.experiment_id,
            experiment_record_id=run.experiment_record_id,
            model_version=str(model.id),
            provenance={"inference_run_id": run.id, "job_id": job.id},
            lineage=(
                [
                    (parent_id, relation)
                    for parent_id, relation in (
                        (model.model_artifact_id, "inferred_by"),
                        (model.evaluation_artifact_id, "inferred_by"),
                    )
                    if parent_id
                ]
            ),
            binding={"observation_unit_id": run.observation_unit_id},
            relation_type="ml_inference_output",
        )

    async def execute_job(self, job_id: int) -> None:
        lifecycle = AnalysisJobLifecycleService(self.db)
        job = await self.db.get(AnalysisJob, job_id)
        if job is None:
            return
        worker_key = "barnes-ml-worker:standalone"
        await self.register_worker(
            worker_key=worker_key,
            runtime_id="builtin-cpu",
            runtime_version="1",
            task_types=[
                "barnes.calibration.train",
                "barnes.calibration.evaluate",
                "barnes.calibration.infer",
            ],
            capabilities={"gpu": False, "model_backend": "deterministic-baseline"},
        )
        try:
            job, attempt, lease_token = await lifecycle.claim(
                job.id, worker_id=worker_key
            )
            await self.db.commit()
        except AnalysisJobLeaseError:
            await self.db.rollback()
            return

        registry = ArtifactRegistryService(self.db, self.store)
        try:
            await lifecycle.progress(
                job.id, attempt.id, lease_token,
                progress=10, current_stage="preparing",
                checkpoint={"job_type": job.job_type},
            )
            if job.job_type == "barnes.calibration.train":
                artifact_id = await self._run_train(job, registry)
            elif job.job_type == "barnes.calibration.evaluate":
                artifact_id = await self._run_evaluate(job, registry)
            elif job.job_type == "barnes.calibration.infer":
                artifact_id = await self._run_inference(job, registry)
            else:
                raise ValueError(f"不支持的 Barnes ML job_type: {job.job_type}")
            await lifecycle.progress(
                job.id, attempt.id, lease_token,
                progress=90, current_stage="publishing",
            )
            await self._attach_output(job, artifact_id)
            await lifecycle.complete(
                job.id, attempt.id, lease_token,
                output_artifact_ids=[artifact_id],
            )
            await self._finish_domain_record(job)
            await registry.commit()
        except Exception as error:
            await registry.rollback()
            fresh = await self.db.get(AnalysisJob, job_id)
            if fresh is not None and fresh.status in {"running", "tracking", "analyzing", "persisting"}:
                attempt_row = (await self.db.execute(
                    select(AnalysisJobAttempt).where(
                        AnalysisJobAttempt.job_id == job_id,
                        AnalysisJobAttempt.attempt_number == fresh.attempt,
                    )
                )).scalar_one_or_none()
                if attempt_row is not None:
                    try:
                        await AnalysisJobLifecycleService(self.db).fail(
                            job_id, attempt_row.id, lease_token,
                            error_code="BARNES_ML_FAILED",
                            error_message=str(error),
                            retry=False,
                        )
                    except AnalysisJobLeaseError:
                        pass
            await self._mark_domain_failed(job_id, str(error))
            await self.db.commit()

    async def _attach_output(self, job: AnalysisJob, artifact_id: int) -> None:
        parameters = job.parameters_snapshot or {}
        if job.job_type == "barnes.calibration.train":
            model = await self.db.get(MlModelVersion, int(parameters["model_version_id"]))
            if model is not None:
                model.model_artifact_id = artifact_id
        elif job.job_type == "barnes.calibration.evaluate":
            model = await self.db.get(MlModelVersion, int(parameters["model_version_id"]))
            if model is not None:
                model.evaluation_artifact_id = artifact_id
        elif job.job_type == "barnes.calibration.infer":
            run = await self.db.get(MlInferenceRun, int(parameters["inference_run_id"]))
            if run is not None:
                run.output_artifact_id = artifact_id

    async def _finish_domain_record(self, job: AnalysisJob) -> None:
        parameters = job.parameters_snapshot or {}
        if job.job_type == "barnes.calibration.infer":
            run = await self.db.get(MlInferenceRun, int(parameters["inference_run_id"]))
            if run is not None:
                run.status = "completed"
                run.completed_at = _now()
        await self.db.flush()

    async def _mark_domain_failed(self, job_id: int, message: str) -> None:
        job = await self.db.get(AnalysisJob, job_id)
        if job is None:
            return
        parameters = job.parameters_snapshot or {}
        if job.job_type == "barnes.calibration.train":
            model = await self.db.get(MlModelVersion, int(parameters.get("model_version_id") or 0))
            if model is not None and model.status not in {"published", "retired"}:
                model.status = "failed"
                model.manifest_json = {**(model.manifest_json or {}), "error": message}
        elif job.job_type == "barnes.calibration.evaluate":
            model = await self.db.get(MlModelVersion, int(parameters.get("model_version_id") or 0))
            if model is not None and model.status != "published":
                model.status = "failed"
        elif job.job_type == "barnes.calibration.infer":
            run = await self.db.get(MlInferenceRun, int(parameters.get("inference_run_id") or 0))
            if run is not None:
                run.status = "failed"
                run.result_json = {"error": message}
        await self.db.flush()


async def execute_barnes_ml_job(job_id: int) -> None:
    from backend.app.models.base import async_session

    async with async_session() as db:
        await BarnesMlService(db).execute_job(int(job_id))
