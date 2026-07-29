"""独立视频预处理工作区 API 数据结构。"""
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class RecordingRegisterRequest(BaseModel):
    project_id: int
    paths: list[str] = Field(min_length=1)


class PreviewManifestRequest(BaseModel):
    sample_interval_sec: float = Field(default=1.0, ge=0.25, le=10.0)


class SegmentValidationRequest(BaseModel):
    duration_sec: float = Field(gt=0)
    segments: list[dict[str, Any]] = Field(default_factory=list)


class RawRecordingUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=300)
    captured_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)
    tags: list[str] | None = None


class RawAcquisitionCreate(BaseModel):
    project_id: int | None = None
    name: str = Field(min_length=1, max_length=200)
    paradigm: str = Field(default="", max_length=20)
    acquired_at: datetime | None = None
    notes: str = Field(default="", max_length=2000)
    recording_ids: list[int] = Field(default_factory=list)
    assignment_rules: list[dict[str, Any]] = Field(default_factory=list)


class RawAcquisitionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    paradigm: str | None = Field(default=None, max_length=20)
    acquired_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=2000)
    status: Literal["draft", "confirmed", "archived"] | None = None
    recording_ids: list[int] | None = None
    assignment_rules: list[dict[str, Any]] | None = None


class AssignmentDraftConfirmRequest(BaseModel):
    output_ids: list[int] = Field(default_factory=list)


class PreprocessOperation(BaseModel):
    type: Literal["grid_split", "crop_rois", "activity_mask", "passthrough"]
    rows: int = Field(default=1, ge=1, le=12)
    cols: int = Field(default=1, ge=1, le=12)
    rois: list[dict[str, Any]] = Field(default_factory=list)
    mask: dict[str, Any] | None = None
    time_segments: list[dict[str, Any]] = Field(default_factory=list)
    start_sec: float = Field(default=0, ge=0)
    end_sec: float | None = Field(default=None, gt=0)
    rotate: Literal[0, 90, 180, 270] = 0

    @model_validator(mode="after")
    def validate_operation(self):
        if self.end_sec is not None and self.end_sec <= self.start_sec:
            raise ValueError("end_sec 必须大于 start_sec")
        for index, segment in enumerate(self.time_segments, start=1):
            start = float(segment.get("start_sec", 0))
            end = segment.get("end_sec")
            if start < 0 or end is None or float(end) <= start:
                raise ValueError(f"第 {index} 个时间段无效")
        if self.type == "crop_rois" and not self.rois:
            raise ValueError("crop_rois 至少需要一个 ROI")
        if self.type == "activity_mask":
            if not self.mask:
                raise ValueError("activity_mask 必须提供 mask")
            shape = self.mask.get("shape")
            if shape not in {"circle", "ellipse", "polygon"}:
                raise ValueError("mask.shape 必须是 circle、ellipse 或 polygon")
            if shape == "circle":
                if float(self.mask.get("radius", 0)) <= 0:
                    raise ValueError("圆形掩膜 radius 必须大于 0")
            elif shape == "ellipse":
                if (
                    float(self.mask.get("radius_x", 0)) <= 0
                    or float(self.mask.get("radius_y", 0)) <= 0
                ):
                    raise ValueError(
                        "椭圆掩膜 radius_x 和 radius_y 必须大于 0"
                    )
            elif len(self.mask.get("points") or []) < 3:
                raise ValueError("多边形掩膜至少需要 3 个点")
        return self


class PreprocessRecipeCreate(BaseModel):
    project_id: int | None = None
    name: str = Field(min_length=1, max_length=200)
    operations: list[PreprocessOperation] = Field(min_length=1)
    materialize: bool = False


class PreprocessExecuteRequest(BaseModel):
    recording_id: int
    recipe_id: int


class PreprocessBatchExecuteRequest(BaseModel):
    recording_ids: list[int] = Field(min_length=1)
    recipe_id: int
    job_id: str | None = Field(default=None, min_length=8, max_length=80)


class AssetAssignmentCreate(BaseModel):
    output_id: int
    experiment_id: int
    mouse_id: int | None = None
    slot_key: str = Field(default="", max_length=50)
    session_number: int | None = Field(default=None, ge=1)
    trial_number: int | None = Field(default=None, ge=1)
    assignment_note: str = Field(default="", max_length=500)
    role: Literal["focal", "stimulus", "partner", "reference"] = "focal"
    phase: str = Field(default="", max_length=50)
    trial: str = Field(default="", max_length=50)
