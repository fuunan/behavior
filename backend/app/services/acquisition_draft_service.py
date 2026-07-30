"""用户定义采集记录和可审阅分配草稿边界。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import select

from backend.app.models.experiment import Experiment
from backend.app.models.mouse import Mouse
from backend.app.models.preprocessing import (
    AssetAssignment, PreprocessOutput, RawAcquisition, RawRecording,
)
from backend.app.models.project import Project
from backend.app.schemas.preprocessing import AssetAssignmentCreate
from backend.app.services.preprocessing_support import PreprocessingContext


class AcquisitionDraftService:
    """草稿规则只产生待确认建议，不从文件名推断正式语义。"""

    def __init__(
        self,
        context: PreprocessingContext,
        assignment_service,
    ):
        self.context = context
        self.db = context.db
        self.assignment_service = assignment_service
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
            assignments.append(await self.assignment_service.assign(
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
