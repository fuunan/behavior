"""科研绘图工作流 API 数据结构。"""
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class ResultDatasetCreate(BaseModel):
    experiment_record_ids: list[int] = Field(default_factory=list)
    experiment_ids: list[int] = Field(default_factory=list)
    name: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def require_source_records(self):
        if not self.experiment_record_ids and not self.experiment_ids:
            raise ValueError("至少选择一条逐鼠实验记录")
        return self


class ResultExportRequest(ResultDatasetCreate):
    format: Literal["long_csv", "wide_csv"] = "long_csv"
    include_excluded: bool = False


class PlotRecipe(BaseModel):
    figure_mode: Literal["single", "core_panel"] = "single"
    panel_metrics: list[str] = Field(default_factory=list)
    language: Literal["en", "zh"] = "en"
    auto_labels: bool = True
    chart_type: Literal["bar", "box", "line"] = "bar"
    metric_key: str = Field(min_length=1)
    group_by: str = "genotype"
    title: str = ""
    x_label: str = ""
    y_label: str = ""
    error_type: Literal["SEM", "SD", "CI95"] = "SEM"
    show_points: bool = True
    show_violin: bool = False
    repeat_handling: Literal[
        "mouse_mean", "latest", "all_sessions"
    ] = "mouse_mean"
    statistics_method: Literal[
        "auto", "none", "unpaired_ttest", "one_way_anova",
        "mann_whitney", "kruskal_wallis",
    ] = "auto"
    significance_label: Literal["stars", "pvalue", "both"] = "stars"
    theme: str = "Nature"
    style: dict[str, Any] = Field(default_factory=dict)


class PlotProjectCreate(BaseModel):
    dataset_id: int
    name: str = Field(default="", max_length=200)
    recipe: PlotRecipe | None = None


class PlotProjectUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    recipe: PlotRecipe | None = None


class PlotRenderRequest(BaseModel):
    format: Literal["png", "svg", "pdf", "tiff"] = "png"
    dpi: int = Field(default=300, ge=72, le=1200)
