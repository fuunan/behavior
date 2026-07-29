"""跨范式统一实验工作流的数据契约。"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class WorkflowImportPreviewRequest(BaseModel):
    paths: list[str] = Field(min_length=1)
    inspect_video: bool = True


class WorkflowImportRow(BaseModel):
    id: str
    source_path: str
    file_name: str
    subject_label: str
    mouse_id: int | None = None
    phase: str = "test"
    recorded_date: str | None = None
    trial_index: int | None = None
    recognition_status: Literal["recognized", "needs_confirmation", "confirmed"] = "recognized"
    fps: float | None = None
    frame_count: int | None = None
    width: int | None = None
    height: int | None = None
    duration_sec: float | None = None
    stored_path: str | None = None
    storage_mode: str | None = None


class WorkflowImportConfirmRequest(BaseModel):
    rows: list[WorkflowImportRow] = Field(min_length=1)
    ingestion_strategy: Literal["auto", "hardlink", "copy", "reference"] = "auto"
    materialize: bool = True


class WorkflowCalibrationRequest(BaseModel):
    config: dict[str, Any]
    video_overrides: dict[str, dict[str, Any]] = Field(default_factory=dict)
    save_as_default: bool = False


class WorkflowBatchConfigurationRequest(BaseModel):
    source_experiment_id: int
    target_record_ids: list[int] = Field(min_length=1)
    apply_calibration: bool = True
    tracking_params: dict[str, Any] = Field(default_factory=dict)
    analysis_params: dict[str, Any] = Field(default_factory=dict)


class WorkflowAnalyzeRequest(BaseModel):
    subject_label: str = Field(min_length=1)
    mouse_id: int | None = None
    video_id: str | None = None
    tracking_mode: Literal["assigned_video", "uploaded_csv"] | None = None
    tracking_params: dict[str, Any] = Field(default_factory=dict)
    tracking_csv_path: str | None = None
    tracking_csv_paths: dict[str, str] | None = None
    tracking_data: list[dict[str, Any]] | dict[str, list[dict[str, Any]]] | None = None
    params: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def tracking_source_required(self):
        if (
            self.tracking_mode == "uploaded_csv"
            and
            self.tracking_data is None
            and not self.tracking_csv_path
            and not self.tracking_csv_paths
        ):
            raise ValueError("导入追踪结果模式必须选择追踪 CSV 文件")
        return self


class ThreeChamberRecalculateRequest(BaseModel):
    social_side: Literal["left", "right"]


class TrajectoryCorrectionRequest(BaseModel):
    phase: str = Field(min_length=1)
    operation: Literal["invalidate_range", "retrack_from_anchor"]
    start_frame: int = Field(ge=0)
    end_frame: int = Field(ge=0)
    anchor_frame: int | None = Field(default=None, ge=0)
    anchor_x: float | None = None
    anchor_y: float | None = None
    note: str = ""

    @model_validator(mode="after")
    def valid_range_and_anchor(self):
        if self.end_frame < self.start_frame:
            raise ValueError("结束帧不能早于开始帧")
        if self.operation == "retrack_from_anchor":
            if self.anchor_frame is None or self.anchor_x is None or self.anchor_y is None:
                raise ValueError("局部重追踪必须提供锚点帧和锚点坐标")
            if not self.start_frame <= self.anchor_frame <= self.end_frame:
                raise ValueError("锚点帧必须位于选中时间区间内")
        return self


class WorkflowReviewRequest(BaseModel):
    action: Literal["confirm", "adjust", "reject"]
    corrected_value: Any = None
    note: str = ""
