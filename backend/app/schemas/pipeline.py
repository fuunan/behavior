"""流水线 Schema"""
from pydantic import BaseModel
from datetime import datetime


class SplitRequest(BaseModel):
    experiment_id: int
    project_id: int = 0
    raw_video_paths: list[str]


class TrackRequest(BaseModel):
    experiment_id: int
    mouse_ids: list[int] | None = None


class AnalyzeRequest(BaseModel):
    experiment_id: int
    mouse_ids: list[int] | None = None
    params: dict = {}


class AggregateRequest(BaseModel):
    experiment_ids: list[int]
    filters: dict = {}  # {"genotype": ["WT"], "sex": ["M"]}


class ExportRequest(BaseModel):
    experiment_ids: list[int]
    mouse_ids: list[int] = []
    format: str = "wide"  # wide / tidy / prism
    output_path: str = ""


class PipelineRunResponse(BaseModel):
    id: int
    experiment_id: int
    step: str
    status: str
    started_at: datetime | None
    completed_at: datetime | None
    error_message: str | None

    model_config = {"from_attributes": True}
