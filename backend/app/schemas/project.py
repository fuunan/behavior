"""项目 Schema"""
from pydantic import BaseModel
from datetime import datetime


class ProjectCreate(BaseModel):
    name: str
    description: str = ""


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None


class ProjectResponse(BaseModel):
    id: int
    org_id: int
    name: str
    description: str
    created_at: datetime
    mouse_count: int = 0
    experiment_count: int = 0

    model_config = {"from_attributes": True}
