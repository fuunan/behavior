"""持久化批量分析计划与逐条任务。"""
from sqlalchemy import Column, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from backend.app.models.base import Base, TimestampMixin


class AnalysisBatch(Base, TimestampMixin):
    __tablename__ = "analysis_batches"

    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    status = Column(String(30), nullable=False, default="queued", index=True)
    requested_backend = Column(String(30), nullable=False, default="auto")
    resource_profile = Column(String(30), nullable=False, default="balanced")
    settings_snapshot = Column(JSON, nullable=False, default=dict)
    started_at = Column(String(40), nullable=True)
    completed_at = Column(String(40), nullable=True)

    jobs = relationship(
        "AnalysisJob",
        back_populates="batch",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="AnalysisJob.id",
    )


class AnalysisJob(Base, TimestampMixin):
    __tablename__ = "analysis_jobs"

    batch_id = Column(Integer, ForeignKey("analysis_batches.id"), nullable=False, index=True)
    experiment_record_id = Column(
        Integer, ForeignKey("experiment_mice.id"), nullable=False, index=True
    )
    experiment_id = Column(Integer, ForeignKey("experiments.id"), nullable=False, index=True)
    mouse_id = Column(Integer, ForeignKey("mice.id"), nullable=False, index=True)
    paradigm = Column(String(20), nullable=False)
    status = Column(String(30), nullable=False, default="queued", index=True)
    progress = Column(Integer, nullable=False, default=0)
    current_stage = Column(String(30), nullable=False, default="queued")
    requested_backend = Column(String(30), nullable=False, default="auto")
    actual_backend = Column(String(30), nullable=True)
    device_info = Column(JSON, nullable=False, default=dict)
    fallback_reason = Column(Text, nullable=True)
    analysis_id = Column(String(80), nullable=True)
    error_code = Column(String(80), nullable=True)
    error_message = Column(Text, nullable=True)
    attempt = Column(Integer, nullable=False, default=0)

    batch = relationship("AnalysisBatch", back_populates="jobs")

