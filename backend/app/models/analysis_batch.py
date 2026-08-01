"""持久化批量分析计划与逐条任务。"""
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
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
    job_type = Column(String(80), nullable=False, default="classic.analysis", index=True)
    input_artifact_ids = Column(JSON, nullable=False, default=list)
    parameters_snapshot = Column(JSON, nullable=False, default=dict)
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
    worker_id = Column(String(120), nullable=True)
    lease_token_hash = Column(String(64), nullable=True)
    lease_expires_at = Column(DateTime, nullable=True, index=True)
    heartbeat_at = Column(DateTime, nullable=True)
    cancel_requested = Column(Boolean, nullable=False, default=False)
    max_attempts = Column(Integer, nullable=False, default=3)
    output_artifact_ids = Column(JSON, nullable=False, default=list)
    checkpoint_json = Column(JSON, nullable=False, default=dict)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    batch = relationship("AnalysisBatch", back_populates="jobs")
    attempts = relationship(
        "AnalysisJobAttempt",
        back_populates="job",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="AnalysisJobAttempt.attempt_number",
    )


class AnalysisJobAttempt(Base, TimestampMixin):
    """One leased execution of a persistent AnalysisJob."""

    __tablename__ = "analysis_job_attempts"
    __table_args__ = (
        UniqueConstraint(
            "job_id", "attempt_number", name="uq_analysis_job_attempt_number"
        ),
    )

    job_id = Column(Integer, ForeignKey("analysis_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    attempt_number = Column(Integer, nullable=False)
    status = Column(String(30), nullable=False, default="leased", index=True)
    worker_id = Column(String(120), nullable=False)
    lease_token_hash = Column(String(64), nullable=False)
    lease_expires_at = Column(DateTime, nullable=False, index=True)
    heartbeat_at = Column(DateTime, nullable=False)
    progress = Column(Integer, nullable=False, default=0)
    current_stage = Column(String(60), nullable=False, default="claimed")
    output_artifact_ids = Column(JSON, nullable=False, default=list)
    checkpoint_json = Column(JSON, nullable=False, default=dict)
    error_code = Column(String(80), nullable=True)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime, nullable=False)
    completed_at = Column(DateTime, nullable=True)

    job = relationship("AnalysisJob", back_populates="attempts")
