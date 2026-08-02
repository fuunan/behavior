"""小鼠服务"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import delete, select, update
from backend.app.models.mouse import Mouse, LifeEvent
from backend.app.models.project import Project
from backend.app.models.experiment import ExperimentMouse
from backend.app.models.user import User


class MouseService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_mice(
        self, user: User, project_id: int,
        genotype: str | None = None, sex: str | None = None, status: str | None = None,
    ) -> list[Mouse]:
        query = (
            select(Mouse)
            .join(Project, Project.id == Mouse.project_id)
            .where(Mouse.project_id == project_id, Project.org_id == user.org_id)
        )
        if genotype:
            query = query.where(Mouse.genotype == genotype)
        if sex:
            query = query.where(Mouse.sex == sex)
        if status:
            query = query.where(Mouse.status == status)
        result = await self.db.execute(query.order_by(Mouse.mouse_id))
        return list(result.scalars().all())

    async def create_mouse(self, user: User, project_id: int, **kwargs) -> Mouse:
        project = await self.db.execute(
            select(Project).where(Project.id == project_id, Project.org_id == user.org_id)
        )
        if project.scalar_one_or_none() is None:
            raise ValueError("项目不存在")
        label = str(kwargs.get("mouse_id", "")).strip()
        duplicate = await self.db.execute(
            select(Mouse.id).where(Mouse.project_id == project_id, Mouse.mouse_id == label)
        )
        if duplicate.scalar_one_or_none() is not None:
            raise ValueError(f"项目内小鼠编号重复: {label}")
        kwargs["mouse_id"] = label
        mouse = Mouse(project_id=project_id, **kwargs)
        self.db.add(mouse)
        await self.db.flush()
        return mouse

    async def get_mouse(self, user: User, mouse_id: int) -> Mouse | None:
        result = await self.db.execute(
            select(Mouse).join(Project, Project.id == Mouse.project_id).where(
                Mouse.id == mouse_id, Project.org_id == user.org_id
            )
        )
        return result.scalar_one_or_none()

    async def update_mouse(self, user: User, mouse_id: int, **kwargs) -> Mouse | None:
        mouse = await self.get_mouse(user, mouse_id)
        if not mouse:
            return None
        allowed = {
            "mouse_id", "ear_tag", "strain_name", "sex", "genotype",
            "birth_date", "wean_date", "cage_id", "sire_id", "dam_id",
            "status", "extra_data",
        }
        for k, v in kwargs.items():
            if k not in allowed:
                continue
            if v is not None:
                setattr(mouse, k, v)
        await self.db.flush()
        return mouse

    async def batch_update(self, user: User, mouse_ids: list[int], updates: dict) -> int:
        allowed = {"cage_id", "status", "strain_name", "genotype"}
        values = {key: value for key, value in updates.items() if key in allowed and value is not None}
        if not values:
            return 0
        result = await self.db.execute(
            update(Mouse).where(
                Mouse.id.in_(mouse_ids),
                Mouse.project_id.in_(select(Project.id).where(Project.org_id == user.org_id)),
            ).values(**values)
        )
        return int(result.rowcount or 0)

    async def add_life_event(self, user: User, mouse_id: int, event_date, event_type: str, detail: str = "") -> LifeEvent:
        if await self.get_mouse(user, mouse_id) is None:
            raise LookupError("mouse_not_found")
        event = LifeEvent(mouse_id=mouse_id, event_date=event_date, event_type=event_type, detail=detail)
        self.db.add(event)
        await self.db.flush()
        return event

    async def batch_add_life_event(
        self,
        user: User,
        mouse_ids: list[int],
        event_date,
        event_type: str,
        detail: str = "",
    ) -> int:
        mice = await self.db.execute(
            select(Mouse.id).join(Project, Project.id == Mouse.project_id).where(
                Mouse.id.in_(mouse_ids), Project.org_id == user.org_id
            )
        )
        existing = list(mice.scalars().all())
        self.db.add_all([
            LifeEvent(
                mouse_id=mouse_id,
                event_date=event_date,
                event_type=event_type,
                detail=detail,
            )
            for mouse_id in existing
        ])
        await self.db.flush()
        return len(existing)

    async def delete_mouse(self, user: User, mouse_id: int) -> bool:
        if await self.get_mouse(user, mouse_id) is None:
            return False
        linked = await self.db.execute(
            select(ExperimentMouse.id).where(ExperimentMouse.mouse_id == mouse_id).limit(1)
        )
        if linked.scalar_one_or_none() is not None:
            raise ValueError("该小鼠已关联实验，请改为归档状态")
        result = await self.db.execute(delete(Mouse).where(Mouse.id == mouse_id))
        return bool(result.rowcount)
