"""Pipeline 配置模型 — 存储可复用的分析流程模板"""
from sqlalchemy import Column, Integer, String, Text, JSON, ForeignKey
from backend.app.models.base import Base, TimestampMixin


class PipelineConfig(Base, TimestampMixin):
    __tablename__ = "pipeline_configs"

    name = Column(String(200), nullable=False)
    description = Column(Text, default="")
    paradigm = Column(String(20), nullable=True, index=True)  # "OF"/"NOR"/"EPM"/"3CT" 或 None(自定义)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=True)
    steps = Column(JSON, nullable=False, default=list)  # [{"type":"split","tool":"four_way","params":{},"order":0}, ...]
    is_default = Column(Integer, default=0)  # 1 = 范式默认模板
