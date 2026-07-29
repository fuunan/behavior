"""项目服务"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from backend.app.models.project import Project
from backend.app.models.user import User

PREPROCESSING_STAGING_PROJECT = "__behaviorapp_preprocessing_staging__"


class ProjectService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_projects(self, user: User) -> list[Project]:
        result = await self.db.execute(
            select(Project).where(
                Project.org_id == user.org_id,
                Project.name != PREPROCESSING_STAGING_PROJECT,
            ).order_by(Project.created_at.desc())
        )
        return list(result.scalars().all())

    async def create_project(self, user: User, name: str, description: str = "") -> Project:
        project = Project(org_id=user.org_id, name=name, description=description, created_by=user.id)
        self.db.add(project)
        await self.db.flush()
        return project

    async def get_or_create_preprocessing_staging(
        self, user: User
    ) -> Project:
        result = await self.db.execute(
            select(Project).where(
                Project.org_id == user.org_id,
                Project.name == PREPROCESSING_STAGING_PROJECT,
            )
        )
        project = result.scalar_one_or_none()
        if project is None:
            project = Project(
                org_id=user.org_id,
                name=PREPROCESSING_STAGING_PROJECT,
                description="BehaviorApp 内部视频预处理暂存区",
                created_by=user.id,
            )
            self.db.add(project)
            await self.db.flush()
        return project

    async def get_project(self, project_id: int, user: User) -> Project | None:
        result = await self.db.execute(
            select(Project).where(Project.id == project_id, Project.org_id == user.org_id)
        )
        return result.scalar_one_or_none()

    async def update_project(
        self,
        project_id: int,
        user: User,
        *,
        name: str | None = None,
        description: str | None = None,
    ) -> Project | None:
        project = await self.get_project(project_id, user)
        if project is None:
            return None
        if name is not None:
            project.name = name
        if description is not None:
            project.description = description
        await self.db.flush()
        return project

    async def delete_project(self, project_id: int, user: User) -> bool:
        project = await self.get_project(project_id, user)
        if not project:
            return False
        await self.db.delete(project)
        return True
