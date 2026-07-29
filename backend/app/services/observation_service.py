"""逐鼠实验输入槽位、人工分配和分析就绪检查。"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models.experiment import Experiment, ExperimentMouse, ObservationUnit
from backend.app.models.mouse import Mouse
from backend.app.paradigms import get_paradigm_definition


class ObservationService:
    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def contract(paradigm: str) -> dict[str, Any]:
        return get_paradigm_definition(paradigm)["input_contract"]

    @classmethod
    def slot_definition(cls, paradigm: str, slot_key: str) -> dict[str, Any]:
        contract = cls.contract(paradigm)
        slot = next(
            (item for item in contract["slots"] if item["key"] == slot_key),
            None,
        )
        if slot is None:
            allowed = ", ".join(item["key"] for item in contract["slots"])
            raise ValueError(f"未知输入槽位 {slot_key}；可选：{allowed}")
        return slot

    async def experiment_record(
        self, experiment_id: int, mouse_id: int
    ) -> ExperimentMouse:
        result = await self.db.execute(
            select(ExperimentMouse).where(
                ExperimentMouse.experiment_id == experiment_id,
                ExperimentMouse.mouse_id == mouse_id,
            )
        )
        record = result.scalar_one_or_none()
        if record is None:
            raise ValueError("该小鼠尚未加入本实验")
        return record

    async def _validate_capacity(
        self,
        record_id: int,
        paradigm: str,
        slot_key: str,
        role: str,
        *,
        exclude_id: int | None = None,
    ) -> None:
        slot = self.slot_definition(paradigm, slot_key)
        maximum = slot.get("max_assets")
        if maximum is None:
            return
        query = select(ObservationUnit.id).where(
            ObservationUnit.experiment_record_id == record_id,
            ObservationUnit.slot_key == slot_key,
            ObservationUnit.role == role,
            ObservationUnit.status == "assigned",
        )
        if exclude_id is not None:
            query = query.where(ObservationUnit.id != exclude_id)
        count = len(list((await self.db.execute(query)).scalars().all()))
        if count >= int(maximum):
            raise ValueError(
                f"{slot['label']}最多允许 {maximum} 个视频子单元；请先撤销原分配"
            )

    async def assign(
        self,
        *,
        experiment: Experiment,
        mouse: Mouse,
        slot_key: str,
        role: str,
        source_kind: str,
        source_ref: str,
        preprocess_output_id: int | None = None,
        assigned_by: int | None = None,
        session_number: int | None = None,
        trial_number: int | None = None,
        assignment_note: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> ObservationUnit:
        record = await self.experiment_record(experiment.id, mouse.id)
        slot = self.slot_definition(experiment.paradigm, slot_key)
        if role not in slot.get("roles", ["focal"]):
            raise ValueError(f"{slot['label']}不接受角色 {role}")
        duplicate = await self.db.execute(
            select(ObservationUnit).where(
                ObservationUnit.experiment_record_id == record.id,
                ObservationUnit.slot_key == slot_key,
                ObservationUnit.source_kind == source_kind,
                ObservationUnit.source_ref == source_ref,
                ObservationUnit.role == role,
                ObservationUnit.status == "assigned",
            )
        )
        existing = duplicate.scalar_one_or_none()
        if existing is not None:
            return existing
        await self._validate_capacity(
            record.id, experiment.paradigm, slot_key, role
        )
        unit = ObservationUnit(
            experiment_record_id=record.id,
            experiment_id=experiment.id,
            mouse_id=mouse.id,
            slot_key=slot_key,
            session_number=session_number,
            trial_number=trial_number,
            role=role,
            source_kind=source_kind,
            source_ref=source_ref,
            preprocess_output_id=preprocess_output_id,
            assigned_by=assigned_by,
            status="assigned",
            assignment_note=assignment_note,
            metadata_json=metadata or {},
        )
        self.db.add(unit)
        await self.db.flush()
        return unit

    async def replace_workflow_imports(
        self,
        experiment: Experiment,
        rows: Iterable[Any],
        materialized_videos: Iterable[dict[str, Any]] | None = None,
    ) -> list[ObservationUnit]:
        materialized_by_id = {
            str(item.get("id")): item
            for item in (materialized_videos or [])
            if item.get("id") is not None
        }
        await self.db.execute(
            delete(ObservationUnit).where(
                ObservationUnit.experiment_id == experiment.id,
                ObservationUnit.source_kind.in_(
                    ["workflow_import", "barnes_import"]
                ),
            )
        )
        created: list[ObservationUnit] = []
        for row in rows:
            mouse_id = getattr(row, "mouse_id", None)
            if mouse_id is None:
                continue
            mouse = await self.db.get(Mouse, mouse_id)
            if mouse is None or mouse.project_id != experiment.project_id:
                raise ValueError("导入视频绑定了无效小鼠")
            slot_key = str(getattr(row, "phase", "") or "")
            trial_number = (
                getattr(row, "trial_in_day", None)
                or getattr(row, "trial_index", None)
            )
            session_number = getattr(row, "day_index", None)
            materialized = materialized_by_id.get(str(row.id), {})
            unit = await self.assign(
                experiment=experiment,
                mouse=mouse,
                slot_key=slot_key,
                role="focal",
                source_kind=(
                    "barnes_import"
                    if experiment.paradigm == "BARNES"
                    else "workflow_import"
                ),
                source_ref=str(row.id),
                session_number=session_number,
                trial_number=trial_number,
                metadata={
                    "file_name": getattr(row, "file_name", ""),
                    "source_path": getattr(row, "source_path", ""),
                    "stored_path": materialized.get("stored_path"),
                    "fps": materialized.get("fps"),
                    "frame_count": materialized.get("frame_count"),
                    "width": materialized.get("width"),
                    "height": materialized.get("height"),
                    "duration_sec": materialized.get("duration_sec"),
                },
            )
            created.append(unit)
        return created

    async def ensure_tracking_inputs(
        self,
        experiment: Experiment,
        mouse: Mouse,
        *,
        tracking_data: Any = None,
        tracking_csv_path: str | None = None,
        tracking_csv_paths: dict[str, str] | None = None,
    ) -> list[ObservationUnit]:
        contract = self.contract(experiment.paradigm)
        sources: dict[str, tuple[str, str]] = {}
        if isinstance(tracking_data, dict):
            for slot_key, rows in tracking_data.items():
                digest = hashlib.sha1(
                    json.dumps(rows, sort_keys=True, default=str).encode("utf-8")
                ).hexdigest()
                sources[str(slot_key)] = ("inline_tracking", digest)
        elif tracking_csv_paths:
            for slot_key, path in tracking_csv_paths.items():
                sources[str(slot_key)] = ("tracking_csv", str(path))
        else:
            required = [
                item for item in contract["slots"] if item.get("required")
            ]
            slot_key = required[0]["key"]
            if tracking_csv_path:
                sources[slot_key] = ("tracking_csv", tracking_csv_path)
            elif tracking_data is not None:
                digest = hashlib.sha1(
                    json.dumps(
                        tracking_data, sort_keys=True, default=str
                    ).encode("utf-8")
                ).hexdigest()
                sources[slot_key] = ("inline_tracking", digest)

        created = []
        for slot_key, (source_kind, source_ref) in sources.items():
            self.slot_definition(experiment.paradigm, slot_key)
            record = await self.experiment_record(experiment.id, mouse.id)
            existing = await self.db.execute(
                select(ObservationUnit).where(
                    ObservationUnit.experiment_record_id == record.id,
                    ObservationUnit.slot_key == slot_key,
                    ObservationUnit.source_kind.in_(
                        ["preprocessing", "workflow_import", "barnes_import"]
                    ),
                )
            )
            if existing.scalars().first() is not None:
                continue
            derived = list((await self.db.execute(
                select(ObservationUnit).where(
                    ObservationUnit.experiment_record_id == record.id,
                    ObservationUnit.slot_key == slot_key,
                    ObservationUnit.role == "focal",
                    ObservationUnit.status == "assigned",
                    ObservationUnit.source_kind.in_(
                        ["inline_tracking", "tracking_csv"]
                    ),
                )
            )).scalars().all())
            derived = [
                unit for unit in derived
                if (unit.metadata_json or {}).get("derived_input") is True
            ]
            for unit in derived:
                unit.status = "superseded"
            if derived:
                await self.db.flush()
            created.append(await self.assign(
                experiment=experiment,
                mouse=mouse,
                slot_key=slot_key,
                role="focal",
                source_kind=source_kind,
                source_ref=source_ref,
                metadata={"derived_input": True},
            ))
        return created

    async def list_units(
        self,
        *,
        experiment_id: int | None = None,
        mouse_id: int | None = None,
        experiment_record_id: int | None = None,
    ) -> list[ObservationUnit]:
        query = select(ObservationUnit).order_by(
            ObservationUnit.slot_key,
            ObservationUnit.session_number,
            ObservationUnit.trial_number,
            ObservationUnit.id,
        )
        if experiment_id is not None:
            query = query.where(ObservationUnit.experiment_id == experiment_id)
        if mouse_id is not None:
            query = query.where(ObservationUnit.mouse_id == mouse_id)
        if experiment_record_id is not None:
            query = query.where(
                ObservationUnit.experiment_record_id == experiment_record_id
            )
        return list((await self.db.execute(query)).scalars().all())

    async def readiness(
        self, experiment: Experiment, mouse_id: int
    ) -> dict[str, Any]:
        record = await self.experiment_record(experiment.id, mouse_id)
        units = await self.list_units(experiment_record_id=record.id)
        contract = self.contract(experiment.paradigm)
        resolved: dict[str, list[int]] = {}
        for unit in units:
            if unit.status == "assigned" and unit.role == "focal":
                resolved.setdefault(unit.slot_key, []).append(unit.id)

        missing = []
        conflicts = []
        for slot in contract["slots"]:
            count = len(resolved.get(slot["key"], []))
            minimum = int(slot.get("min_assets") or 0)
            maximum = slot.get("max_assets")
            if slot.get("required") and count < minimum:
                missing.append({
                    "slot_key": slot["key"],
                    "label": slot["label"],
                    "required": minimum,
                    "actual": count,
                })
            if maximum is not None and count > int(maximum):
                conflicts.append({
                    "slot_key": slot["key"],
                    "label": slot["label"],
                    "maximum": int(maximum),
                    "actual": count,
                })
        return {
            "ready": not missing and not conflicts,
            "experiment_id": experiment.id,
            "experiment_record_id": record.id,
            "mouse_id": mouse_id,
            "paradigm": experiment.paradigm,
            "contract": contract,
            "missing_slots": missing,
            "conflicts": conflicts,
            "warnings": [],
            "resolved_assets": resolved,
            "observation_units": [
                {
                    "id": unit.id,
                    "slot_key": unit.slot_key,
                    "session_number": unit.session_number,
                    "trial_number": unit.trial_number,
                    "role": unit.role,
                    "source_kind": unit.source_kind,
                    "source_ref": unit.source_ref,
                    "preprocess_output_id": unit.preprocess_output_id,
                    "assigned_by": unit.assigned_by,
                    "status": unit.status,
                    "metadata": unit.metadata_json or {},
                }
                for unit in units
            ],
        }

    @staticmethod
    def analysis_unit_ids(
        readiness: dict[str, Any], *, video_id: str | None = None
    ) -> list[int]:
        units = readiness.get("observation_units") or []
        if video_id:
            matched = [
                int(unit["id"]) for unit in units
                if str(unit.get("source_ref")) == str(video_id)
                and unit.get("status") == "assigned"
            ]
            if matched:
                return sorted(set(matched))
        return sorted({
            int(unit_id)
            for values in readiness.get("resolved_assets", {}).values()
            for unit_id in values
        })

    async def delete_unit(self, unit_id: int) -> bool:
        unit = await self.db.get(ObservationUnit, unit_id)
        if unit is None:
            return False
        await self.db.delete(unit)
        await self.db.flush()
        return True
