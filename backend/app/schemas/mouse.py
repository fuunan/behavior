"""小鼠 Schema"""
from typing import Any, Literal

from pydantic import BaseModel, Field
from datetime import date, datetime


class LifeEventCreate(BaseModel):
    event_date: date
    event_type: str
    detail: str = ""


class LifeEventResponse(BaseModel):
    id: int
    event_date: date
    event_type: str
    detail: str

    model_config = {"from_attributes": True}


class MouseCreate(BaseModel):
    mouse_id: str = Field(min_length=1, max_length=100)
    ear_tag: str = ""
    strain_name: str = ""
    sex: Literal["M", "F", ""] = ""
    genotype: str = ""
    birth_date: date | None = None
    wean_date: date | None = None
    cage_id: str = ""
    sire_id: int | None = None
    dam_id: int | None = None
    status: str = "active"
    extra_data: dict[str, Any] = Field(default_factory=dict)


class MouseUpdate(BaseModel):
    mouse_id: str | None = Field(default=None, min_length=1, max_length=100)
    ear_tag: str | None = None
    strain_name: str | None = None
    sex: Literal["M", "F", ""] | None = None
    genotype: str | None = None
    birth_date: date | None = None
    wean_date: date | None = None
    cage_id: str | None = None
    sire_id: int | None = None
    dam_id: int | None = None
    status: str | None = None
    extra_data: dict[str, Any] | None = None


class MouseBatchFields(BaseModel):
    cage_id: str | None = None
    status: str | None = None
    strain_name: str | None = None
    genotype: str | None = None


class BatchUpdateRequest(BaseModel):
    mouse_ids: list[int] = Field(min_length=1)
    updates: MouseBatchFields


class BatchLifeEventRequest(BaseModel):
    mouse_ids: list[int] = Field(min_length=1)
    event_date: date
    event_type: str
    detail: str = ""


class MouseImportRequest(BaseModel):
    project_id: int = Field(ge=1)
    rows: list[MouseCreate] = Field(min_length=1)


class MouseResponse(BaseModel):
    id: int
    project_id: int
    mouse_id: str
    ear_tag: str
    strain_name: str
    sex: str
    genotype: str
    birth_date: date | None
    wean_date: date | None
    cage_id: str
    sire_id: int | None
    dam_id: int | None
    status: str
    extra_data: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    life_events: list[LifeEventResponse] = []

    model_config = {"from_attributes": True}
