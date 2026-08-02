"""逐鼠实验档案服务（Experiment 仅作内部兼容容器）。"""
from datetime import datetime, time

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import delete, func, select
from backend.app.models.experiment import (
    AnalysisResult,
    Experiment,
    ExperimentFile,
    ExperimentMouse,
)
from backend.app.models.mouse import Mouse
from backend.app.models.preprocessing import AssetAssignment
from backend.app.models.project import Project
from backend.app.models.user import User


class ExperimentService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_by_project(self, user: User, project_id: int) -> list[Experiment]:
        result = await self.db.execute(
            select(Experiment).join(Project, Project.id == Experiment.project_id).where(
                Experiment.project_id == project_id, Project.org_id == user.org_id
            ).order_by(Experiment.created_at.desc())
        )
        return list(result.scalars().all())

    async def create(
        self,
        user: User,
        project_id: int,
        name: str,
        paradigm: str,
        experiment_date=None,
        performed_at: datetime | None = None,
        params: dict = None,
        created_by: int = None,
        mouse_ids: list[int] | None = None,
    ) -> Experiment:
        if user is not None:
            project = await self.db.execute(
                select(Project.id).where(Project.id == project_id, Project.org_id == user.org_id)
            )
            if project.scalar_one_or_none() is None:
                raise ValueError("project_not_found")
        exp = Experiment(
            project_id=project_id,
            name=name,
            paradigm=paradigm,
            experiment_date=(
                experiment_date
                if experiment_date is not None
                else performed_at.date() if performed_at is not None else None
            ),
            status="pending",
            params=params or {},
            created_by=created_by,
        )
        self.db.add(exp)
        await self.db.flush()
        if mouse_ids:
            await self.set_mice(exp, mouse_ids, performed_at=performed_at)
        return exp

    async def get(self, user: User, experiment_id: int) -> Experiment | None:
        result = await self.db.execute(
            select(Experiment).join(Project, Project.id == Experiment.project_id).where(
                Experiment.id == experiment_id, Project.org_id == user.org_id
            )
        )
        return result.scalar_one_or_none()

    async def delete(self, user: User, experiment_id: int) -> bool:
        exp = await self.get(user, experiment_id)
        if not exp:
            return False
        await self.db.delete(exp)
        return True

    async def list_mice(self, user: User, experiment_id: int) -> list[Mouse]:
        result = await self.db.execute(
            select(Mouse)
            .join(ExperimentMouse, ExperimentMouse.mouse_id == Mouse.id)
            .join(Experiment, Experiment.id == ExperimentMouse.experiment_id)
            .join(Project, Project.id == Experiment.project_id)
            .where(ExperimentMouse.experiment_id == experiment_id, Project.org_id == user.org_id)
            .order_by(Mouse.mouse_id)
        )
        return list(result.scalars().all())

    async def _next_repeat_number(self, mouse_id: int, paradigm: str) -> int:
        result = await self.db.execute(
            select(func.max(ExperimentMouse.repeat_number))
            .join(Experiment, Experiment.id == ExperimentMouse.experiment_id)
            .where(
                ExperimentMouse.mouse_id == mouse_id,
                Experiment.paradigm == paradigm,
            )
        )
        return int(result.scalar_one_or_none() or 0) + 1

    @staticmethod
    def _default_performed_at(
        experiment: Experiment, performed_at: datetime | None
    ) -> datetime | None:
        if performed_at is not None:
            return performed_at
        if experiment.experiment_date is not None:
            return datetime.combine(experiment.experiment_date, time.min)
        return None

    async def set_mice(
        self,
        experiment: Experiment,
        mouse_ids: list[int],
        *,
        performed_at: datetime | None = None,
    ) -> list[Mouse]:
        normalized = sorted(set(mouse_ids))
        mice_result = await self.db.execute(
            select(Mouse).where(
                Mouse.id.in_(normalized),
                Mouse.project_id == experiment.project_id,
            )
        )
        mice = list(mice_result.scalars().all())
        if len(mice) != len(normalized):
            raise ValueError("存在不属于当前项目的小鼠")
        current_result = await self.db.execute(
            select(ExperimentMouse).where(
                ExperimentMouse.experiment_id == experiment.id
            )
        )
        current = list(current_result.scalars().all())
        current_by_mouse = {item.mouse_id: item for item in current}
        wanted = set(normalized)
        for item in current:
            if item.mouse_id not in wanted:
                await self.db.delete(item)
        for mouse_id in normalized:
            if mouse_id not in current_by_mouse:
                self.db.add(ExperimentMouse(
                    experiment_id=experiment.id,
                    mouse_id=mouse_id,
                    performed_at=self._default_performed_at(
                        experiment, performed_at
                    ),
                    repeat_number=await self._next_repeat_number(
                        mouse_id, experiment.paradigm
                    ),
                    status="pending",
                ))
        await self.db.flush()
        return mice

    async def list_mouse_records(
        self, user: User, mouse_id: int
    ) -> list[tuple[ExperimentMouse, Experiment, Mouse]]:
        result = await self.db.execute(
            select(ExperimentMouse, Experiment, Mouse)
            .join(Experiment, Experiment.id == ExperimentMouse.experiment_id)
            .join(Mouse, Mouse.id == ExperimentMouse.mouse_id)
            .join(Project, Project.id == Experiment.project_id)
            .where(ExperimentMouse.mouse_id == mouse_id, Project.org_id == user.org_id)
            .order_by(
                ExperimentMouse.performed_at.desc(),
                Experiment.experiment_date.desc(),
                ExperimentMouse.id.desc(),
            )
        )
        rows = list(result.all())
        # 兼容旧数据库中已存在但尚未编号的关联记录。
        by_paradigm: dict[str, list[ExperimentMouse]] = {}
        for record, experiment, _mouse in reversed(rows):
            by_paradigm.setdefault(experiment.paradigm, []).append(record)
        changed = False
        for records in by_paradigm.values():
            used = {item.repeat_number for item in records if item.repeat_number}
            next_number = 1
            for record in records:
                if record.repeat_number is not None:
                    continue
                while next_number in used:
                    next_number += 1
                record.repeat_number = next_number
                used.add(next_number)
                next_number += 1
                changed = True
        if changed:
            await self.db.flush()
        return rows

    async def list_project_records(
        self, user: User, project_id: int
    ) -> list[tuple[ExperimentMouse, Experiment, Mouse]]:
        """列出项目中的逐鼠实验记录，不把共享批次当作选择单位。"""
        result = await self.db.execute(
            select(ExperimentMouse, Experiment, Mouse)
            .join(Experiment, Experiment.id == ExperimentMouse.experiment_id)
            .join(Mouse, Mouse.id == ExperimentMouse.mouse_id)
            .join(Project, Project.id == Experiment.project_id)
            .where(Experiment.project_id == project_id, Project.org_id == user.org_id)
            .order_by(
                ExperimentMouse.performed_at.desc(),
                Experiment.experiment_date.desc(),
                Mouse.mouse_id,
                ExperimentMouse.id.desc(),
            )
        )
        return list(result.all())

    async def create_mouse_record(
        self,
        mouse: Mouse,
        *,
        name: str,
        paradigm: str,
        performed_at: datetime,
        repeat_number: int | None = None,
        status: str = "pending",
        notes: str = "",
        params: dict | None = None,
        extra_data: dict | None = None,
        created_by: int | None = None,
        user: User,
    ) -> ExperimentMouse:
        from backend.app.paradigms import get_paradigm_definition

        normalized_paradigm = paradigm.upper()
        get_paradigm_definition(normalized_paradigm)
        if mouse.birth_date and performed_at.date() < mouse.birth_date:
            raise ValueError("实验时间不能早于小鼠出生日期")
        experiment = await self.create(
            user=user,
            project_id=mouse.project_id,
            name=name,
            paradigm=normalized_paradigm,
            experiment_date=performed_at.date(),
            performed_at=performed_at,
            params=params or {},
            created_by=created_by,
            mouse_ids=[mouse.id],
        )
        record_result = await self.db.execute(
            select(ExperimentMouse).where(
                ExperimentMouse.experiment_id == experiment.id,
                ExperimentMouse.mouse_id == mouse.id,
            )
        )
        record = record_result.scalar_one()
        if repeat_number is not None:
            await self._ensure_repeat_available(
                mouse.id, normalized_paradigm, repeat_number, exclude_id=record.id
            )
            record.repeat_number = repeat_number
        record.status = status
        record.notes = notes
        record.extra_data = extra_data or {}
        await self.db.flush()
        return record

    async def get_mouse_record(
        self, user: User, mouse_id: int, record_id: int
    ) -> tuple[ExperimentMouse, Experiment, Mouse] | None:
        result = await self.db.execute(
            select(ExperimentMouse, Experiment, Mouse)
            .join(Experiment, Experiment.id == ExperimentMouse.experiment_id)
            .join(Mouse, Mouse.id == ExperimentMouse.mouse_id)
            .join(Project, Project.id == Experiment.project_id)
            .where(
                ExperimentMouse.id == record_id,
                ExperimentMouse.mouse_id == mouse_id,
                Project.org_id == user.org_id,
            )
        )
        return result.one_or_none()

    async def _ensure_repeat_available(
        self,
        mouse_id: int,
        paradigm: str,
        repeat_number: int,
        *,
        exclude_id: int | None = None,
    ) -> None:
        query = (
            select(ExperimentMouse.id)
            .join(Experiment, Experiment.id == ExperimentMouse.experiment_id)
            .where(
                ExperimentMouse.mouse_id == mouse_id,
                Experiment.paradigm == paradigm,
                ExperimentMouse.repeat_number == repeat_number,
            )
        )
        if exclude_id is not None:
            query = query.where(ExperimentMouse.id != exclude_id)
        if (await self.db.execute(query.limit(1))).scalar_one_or_none() is not None:
            raise ValueError(
                f"该小鼠的 {paradigm} 第 {repeat_number} 次实验已经存在"
            )

    async def update_mouse_record(
        self,
        user: User,
        mouse_id: int,
        record_id: int,
        **updates,
    ) -> ExperimentMouse | None:
        row = await self.get_mouse_record(user, mouse_id, record_id)
        if row is None:
            return None
        record, experiment, mouse = row
        shared_updates = {
            key for key in ("experiment_name", "paradigm", "params")
            if key in updates and updates[key] is not None
        }
        if shared_updates and len(experiment.experiment_mice) > 1:
            raise ValueError("多鼠共享批次的名称、范式和参数请在实验批次中统一修改")
        if updates.get("experiment_name") is not None:
            experiment.name = updates["experiment_name"].strip()
        requested_paradigm = (
            str(updates["paradigm"]).upper()
            if updates.get("paradigm") is not None
            else experiment.paradigm
        )
        if requested_paradigm != experiment.paradigm:
            from backend.app.paradigms import get_paradigm_definition

            get_paradigm_definition(requested_paradigm)
            if any(
                item.mouse_id == mouse_id
                for item in (experiment.analysis_results or [])
            ):
                raise ValueError("已有分析结果的实验不能直接修改范式")
            target_repeat = (
                updates.get("repeat_number") or record.repeat_number or 1
            )
            await self._ensure_repeat_available(
                mouse_id,
                requested_paradigm,
                target_repeat,
                exclude_id=record.id,
            )
            experiment.paradigm = requested_paradigm
        if updates.get("params") is not None:
            experiment.params = updates["params"]
        performed_at = updates.get("performed_at")
        if performed_at is not None:
            if mouse.birth_date and performed_at.date() < mouse.birth_date:
                raise ValueError("实验时间不能早于小鼠出生日期")
            record.performed_at = performed_at
            if len(experiment.experiment_mice) == 1:
                experiment.experiment_date = performed_at.date()
        repeat_number = updates.get("repeat_number")
        if repeat_number is not None and repeat_number != record.repeat_number:
            await self._ensure_repeat_available(
                mouse_id,
                requested_paradigm,
                repeat_number,
                exclude_id=record.id,
            )
            record.repeat_number = repeat_number
        for field in ("status", "notes", "extra_data"):
            if field in updates and updates[field] is not None:
                setattr(record, field, updates[field])
        await self.db.flush()
        return record

    async def delete_mouse_record(self, user: User, mouse_id: int, record_id: int) -> bool:
        row = await self.get_mouse_record(user, mouse_id, record_id)
        if row is None:
            return False
        record, _experiment, _mouse = row
        # 删除的是该鼠在该批次中的档案及其逐鼠派生产物；共享批次与
        # 其他小鼠的数据保持不变。
        await self.db.execute(
            delete(AssetAssignment).where(
                AssetAssignment.experiment_id == record.experiment_id,
                AssetAssignment.mouse_id == mouse_id,
            )
        )
        await self.db.execute(
            delete(ExperimentFile).where(
                ExperimentFile.experiment_id == record.experiment_id,
                ExperimentFile.mouse_id == mouse_id,
            )
        )
        await self.db.execute(
            delete(AnalysisResult).where(
                AnalysisResult.experiment_id == record.experiment_id,
                AnalysisResult.mouse_id == mouse_id,
            )
        )
        await self.db.delete(record)
        await self.db.flush()
        return True
