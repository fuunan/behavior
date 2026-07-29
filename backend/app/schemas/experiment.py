"""实验 Schema"""
from typing import Any

from pydantic import BaseModel, Field
from datetime import date, datetime


class ExperimentCreate(BaseModel):
    name: str
    paradigm: str  # OF / NOR / EPM / 3CT / BARNES
    experiment_date: date | None = None
    performed_at: datetime | None = None
    mouse_ids: list[int] = Field(default_factory=list)
    params: dict = Field(default_factory=dict)


class ExperimentMiceUpdate(BaseModel):
    mouse_ids: list[int] = Field(default_factory=list)
    performed_at: datetime | None = None


class ExperimentSubjectResponse(BaseModel):
    id: int
    mouse_id: str
    sex: str
    genotype: str
    strain_name: str
    cage_id: str
    status: str

class ExperimentResponse(BaseModel):
    id: int
    project_id: int
    name: str
    paradigm: str
    experiment_date: date | None
    status: str
    params: dict
    created_at: datetime
    mouse_count: int = 0

    model_config = {"from_attributes": True}


class ExperimentResultResponse(BaseModel):
    mouse_id: int
    mouse_name: str
    indicators: dict


class MouseExperimentRecordCreate(BaseModel):
    """从单只小鼠档案创建一条实验记录。"""

    name: str = Field(min_length=1, max_length=200)
    paradigm: str
    performed_at: datetime
    repeat_number: int | None = Field(default=None, ge=1)
    status: str = "pending"
    notes: str = Field(default="", max_length=2000)
    params: dict[str, Any] = Field(default_factory=dict)
    extra_data: dict[str, Any] = Field(default_factory=dict)


class MouseExperimentRecordUpdate(BaseModel):
    """逐鼠实验记录可编辑字段。

    新记录均为单鼠独立记录；旧版多鼠共享容器中的公共字段保持只读。
    """

    experiment_name: str | None = Field(
        default=None, min_length=1, max_length=200
    )
    paradigm: str | None = None
    performed_at: datetime | None = None
    repeat_number: int | None = Field(default=None, ge=1)
    status: str | None = None
    notes: str | None = Field(default=None, max_length=2000)
    params: dict[str, Any] | None = None
    extra_data: dict[str, Any] | None = None


class MouseExperimentRecordResponse(BaseModel):
    id: int
    experiment_id: int
    project_id: int
    mouse_db_id: int
    mouse_id: str
    experiment_name: str
    paradigm: str
    performed_at: datetime | None
    repeat_number: int
    age_days: int | None
    age_weeks: float | None
    status: str
    notes: str
    params: dict[str, Any]
    extra_data: dict[str, Any]
    has_video: bool = False
    has_result: bool = False
    batch_mouse_count: int = 1
    created_at: datetime
