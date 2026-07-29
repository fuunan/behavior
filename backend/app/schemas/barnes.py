"""Barnes 工作流的稳定 API 数据契约。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class BarnesImportPreviewRequest(BaseModel):
    paths: list[str] = Field(min_length=1)
    inspect_video: bool = True


class BarnesVideoRow(BaseModel):
    id: str
    source_path: str
    file_name: str
    mouse_label: str
    mouse_id: int | None = None
    recorded_date: str | None = None
    phase: Literal["training", "probe"]
    day_index: int = Field(ge=1)
    trial_index: int | None = Field(default=None, ge=1)
    trial_in_day: int | None = Field(default=None, ge=1)
    recognition_status: Literal["recognized", "needs_confirmation", "confirmed"] = "recognized"
    fps: float | None = None
    frame_count: int | None = None
    width: int | None = None
    height: int | None = None
    duration_sec: float | None = None
    stored_path: str | None = None
    storage_mode: str | None = None


class BarnesImportConfirmRequest(BaseModel):
    project_id: int = Field(ge=1)
    rows: list[BarnesVideoRow] = Field(min_length=1)
    ingestion_strategy: Literal["auto", "hardlink", "copy", "reference"] = "auto"
    materialize: bool = True


class BarnesHole(BaseModel):
    number: int = Field(ge=1)
    cx: float
    cy: float
    radius: float = Field(gt=0)


class BarnesCalibrationRequest(BaseModel):
    target_hole: int = Field(ge=1)
    holes: list[BarnesHole] = Field(min_length=1)
    arena: dict[str, float] = Field(default_factory=dict)
    pixel2cm: float = Field(default=1.0, gt=0)
    max_duration_sec: float = Field(default=300.0, gt=0)
    start_rule: Literal["cover_removed", "manual"] = "cover_removed"
    end_rule: Literal["whole_body_in_escape_box", "manual"] = "whole_body_in_escape_box"
    video_overrides: dict[str, dict[str, Any]] = Field(default_factory=dict)
    save_as_default: bool = False
    canvas_size: dict[str, float] = Field(default_factory=dict)
    scale_line: dict[str, Any] = Field(default_factory=dict)

    @field_validator("target_hole")
    @classmethod
    def target_must_be_positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("target_hole 必须大于 0")
        return value


class BarnesAnalyzeRequest(BaseModel):
    mouse_label: str = Field(min_length=1)
    mouse_id: int | None = None
    video_id: str | None = None
    tracking_csv_path: str | None = None
    tracking_data: list[dict[str, Any]] | None = None
    params: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def tracking_source_required(self):
        if self.tracking_data is None and not self.tracking_csv_path:
            raise ValueError("tracking_csv_path 与 tracking_data 至少提供一个")
        return self


class BarnesReviewResolveRequest(BaseModel):
    action: Literal["confirm", "adjust", "not_escaped"]
    corrected_time_sec: float | None = Field(default=None, ge=0)
    note: str = ""


class MCPRequest(BaseModel):
    jsonrpc: Literal["2.0"] = "2.0"
    id: str | int | None = None
    method: str
    params: dict[str, Any] = Field(default_factory=dict)
