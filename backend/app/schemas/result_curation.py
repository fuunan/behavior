"""Contracts for the mouse experiment database and curated statistical result."""
from typing import Literal

from pydantic import BaseModel, Field


class ResultCurationUpdate(BaseModel):
    record_semantics: Literal["replicate", "retest", "longitudinal", "protocol"] = "replicate"
    aggregation_method: Literal[
        "all_sessions", "latest", "specific", "mean", "median",
        "trimmed_mean", "manual_mean",
    ] = "mean"
    included_record_ids: list[int] = Field(default_factory=list)
    excluded_record_ids: list[int] = Field(default_factory=list)
    notes: str = Field(default="", max_length=2000)


class CuratedDatasetCreate(BaseModel):
    project_id: int
    paradigm: str = Field(min_length=1, max_length=10)
    mouse_ids: list[int] = Field(min_length=1)
    name: str = Field(default="", max_length=200)


class CuratedExportRequest(CuratedDatasetCreate):
    format: Literal["long_csv", "wide_csv"] = "long_csv"
    include_excluded: bool = False
