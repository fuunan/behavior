"""分析后科研绘图领域模型。"""
from sqlalchemy import Column, String, Integer, ForeignKey, JSON, Text

from backend.app.models.base import Base, TimestampMixin


class ResultDataset(Base, TimestampMixin):
    """动态物化的整洁结果数据集；来源规则归小鼠实验数据库管理。"""

    __tablename__ = "result_datasets"

    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    experiment_id = Column(Integer, ForeignKey("experiments.id"), nullable=True, index=True)
    name = Column(String(200), nullable=False)
    paradigm = Column(String(20), nullable=False, default="")
    kind = Column(String(20), nullable=False, default="metric")
    schema_version = Column(String(20), nullable=False, default="1.0")
    rows = Column(JSON, nullable=False, default=list)
    source_analysis_ids = Column(JSON, nullable=False, default=list)
    provenance = Column(JSON, nullable=False, default=dict)
    status = Column(String(20), nullable=False, default="ready")


class PlotProject(Base, TimestampMixin):
    """可编辑、可复现的绘图项目。"""

    __tablename__ = "plot_projects"

    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    dataset_id = Column(Integer, ForeignKey("result_datasets.id"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    recipe_version = Column(String(20), nullable=False, default="1.0")
    recipe = Column(JSON, nullable=False, default=dict)
    statistics = Column(JSON, nullable=False, default=dict)
    status = Column(String(20), nullable=False, default="draft")


class FigureArtifact(Base, TimestampMixin):
    """绘图项目的一次确定性渲染产物。"""

    __tablename__ = "figure_artifacts"

    plot_project_id = Column(Integer, ForeignKey("plot_projects.id"), nullable=False, index=True)
    artifact_type = Column(String(30), nullable=False, default="figure")
    format = Column(String(20), nullable=False)
    file_path = Column(Text, nullable=False)
    mime_type = Column(String(100), nullable=False)
    file_size = Column(Integer, nullable=False, default=0)
    checksum = Column(String(64), nullable=False, default="")
    metadata_json = Column(JSON, nullable=False, default=dict)
