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
        "queued", "running", "tracking", "analyzing", "persisting", "review_pending",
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


class AnalysisJobClaimRequest(BaseModel):
    worker_id: str = Field(min_length=1, max_length=120)
    lease_seconds: int = Field(default=120, ge=10, le=3600)


class AnalysisJobHeartbeatRequest(BaseModel):
    attempt_id: int
    lease_token: str = Field(min_length=16)
    lease_seconds: int = Field(default=120, ge=10, le=3600)


class AnalysisJobProgressRequest(BaseModel):
    attempt_id: int
    lease_token: str = Field(min_length=16)
    progress: int = Field(ge=0, le=100)
    current_stage: str = Field(min_length=1, max_length=60)
    checkpoint: dict[str, Any] = Field(default_factory=dict)


class AnalysisJobCompleteRequest(BaseModel):
    attempt_id: int
    lease_token: str = Field(min_length=16)
    output_artifact_ids: list[int] = Field(default_factory=list)


class AnalysisJobCancelRequest(BaseModel):
    attempt_id: int
    lease_token: str = Field(min_length=16)


class AnalysisJobFailRequest(BaseModel):
    attempt_id: int
    lease_token: str = Field(min_length=16)
    error_code: str = Field(min_length=1, max_length=80)
    error_message: str = Field(min_length=1)
    retry: bool = True
