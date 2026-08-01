"""Barnes ML vertical-slice API contracts."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.app.schemas.barnes import BarnesCalibrationRequest


class BarnesMlDatasetCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    observation_unit_ids: list[int] = Field(min_length=1)
    dataset_key: str = Field(default="barnes-calibration", min_length=1, max_length=100)
    annotation_kind: Literal["barnes_calibration"] = "barnes_calibration"
    metadata: dict[str, Any] = Field(default_factory=dict)


class BarnesMlSuggestionRequest(BaseModel):
    algorithm: str = Field(default="builtin-barnes-calibration-v1", min_length=1, max_length=80)


class BarnesMlAnnotationConfirmRequest(BaseModel):
    calibration: BarnesCalibrationRequest
    note: str = ""


class BarnesMlTrainRequest(BaseModel):
    dataset_id: int = Field(gt=0)
    model_key: str = Field(default="barnes-calibration", min_length=1, max_length=100)
    version_label: str = Field(default="v1", min_length=1, max_length=80)
    model_type: str = Field(default="barnes-calibration-heuristic", min_length=1, max_length=80)


class BarnesMlEvaluateRequest(BaseModel):
    model_version_id: int = Field(gt=0)


class BarnesMlPublishRequest(BaseModel):
    model_version_id: int = Field(gt=0)
    approval_note: str = ""


class BarnesMlInferenceRequest(BaseModel):
    model_version_id: int = Field(gt=0)
    observation_unit_id: int = Field(gt=0)


class BarnesMlWorkerRegisterRequest(BaseModel):
    worker_key: str = Field(min_length=1, max_length=120)
    runtime_id: str = Field(default="builtin-cpu", min_length=1, max_length=80)
    runtime_version: str = Field(default="1", min_length=1, max_length=80)
    task_types: list[str] = Field(default_factory=lambda: [
        "barnes.calibration.train",
        "barnes.calibration.evaluate",
        "barnes.calibration.infer",
    ])
    capabilities: dict[str, Any] = Field(default_factory=dict)
