"""批量分析队列 API 数据契约。"""
from typing import Any, Literal

from pydantic import BaseModel, Field


BackendName = Literal["auto", "cpu_opencv", "cuda_opencv"]


class AnalysisBatchCreate(BaseModel):
    project_id: int
    record_ids: list[int] = Field(min_length=1)
    name: str = "本地批量分析"
    requested_backend: BackendName = "auto"
    resource_profile: Literal["safe", "balanced", "fast"] = "balanced"
    settings_snapshot: dict[str, Any] = Field(default_factory=dict)


class AnalysisJobUpdate(BaseModel):
    status: Literal[
        "queued", "running", "tracking", "analyzing", "review_pending",
        "completed", "accepted", "rejected", "failed", "canceled",
    ]
    progress: int = Field(default=0, ge=0, le=100)
    current_stage: str = "queued"
    actual_backend: str | None = None
    device_info: dict[str, Any] = Field(default_factory=dict)
    fallback_reason: str | None = None
    analysis_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
