"""Persistent control-plane records for the first Barnes ML vertical slice."""
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from backend.app.models.base import Base, TimestampMixin


class MlDataset(Base, TimestampMixin):
    """An explicit, versioned set of ObservationUnits selected by a user."""

    __tablename__ = "ml_datasets"
    __table_args__ = (
        UniqueConstraint(
            "experiment_record_id", "dataset_key", "version",
            name="uq_ml_dataset_record_key_version",
        ),
    )

    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    experiment_id = Column(Integer, ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True)
    experiment_record_id = Column(Integer, ForeignKey("experiment_mice.id", ondelete="CASCADE"), nullable=False, index=True)
    paradigm = Column(String(20), nullable=False, index=True)
    dataset_key = Column(String(100), nullable=False)
    name = Column(String(200), nullable=False)
    annotation_kind = Column(String(60), nullable=False, default="barnes_calibration")
    status = Column(String(30), nullable=False, default="draft", index=True)
    version = Column(Integer, nullable=False, default=1)
    source_observation_unit_ids = Column(JSON, nullable=False, default=list)
    metadata_json = Column(JSON, nullable=False, default=dict)
    frozen_at = Column(DateTime, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    samples = relationship(
        "MlDatasetSample",
        back_populates="dataset",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="MlDatasetSample.id",
    )
    annotations = relationship(
        "MlAnnotation",
        back_populates="dataset",
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="MlAnnotation.id",
    )


class MlDatasetSample(Base, TimestampMixin):
    """A sample tied to one explicit ObservationUnit and frame."""

    __tablename__ = "ml_dataset_samples"
    __table_args__ = (
        UniqueConstraint(
            "dataset_id", "observation_unit_id", "frame_index",
            name="uq_ml_dataset_sample_unit_frame",
        ),
    )

    dataset_id = Column(Integer, ForeignKey("ml_datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    observation_unit_id = Column(Integer, ForeignKey("observation_units.id", ondelete="CASCADE"), nullable=False, index=True)
    frame_index = Column(Integer, nullable=False, default=0)
    time_sec = Column(Float, nullable=False, default=0.0)
    source_artifact_id = Column(Integer, ForeignKey("artifacts.id", ondelete="SET NULL"), nullable=True, index=True)
    sample_key = Column(String(180), nullable=False)
    metadata_json = Column(JSON, nullable=False, default=dict)

    dataset = relationship("MlDataset", back_populates="samples")


class MlAnnotation(Base, TimestampMixin):
    """Suggested or human-confirmed calibration annotation."""

    __tablename__ = "ml_annotations"
    __table_args__ = (
        UniqueConstraint(
            "dataset_id", "sample_id", "revision",
            name="uq_ml_annotation_sample_revision",
        ),
    )

    dataset_id = Column(Integer, ForeignKey("ml_datasets.id", ondelete="CASCADE"), nullable=False, index=True)
    sample_id = Column(Integer, ForeignKey("ml_dataset_samples.id", ondelete="CASCADE"), nullable=False, index=True)
    observation_unit_id = Column(Integer, ForeignKey("observation_units.id", ondelete="CASCADE"), nullable=False, index=True)
    annotation_kind = Column(String(60), nullable=False, default="barnes_calibration")
    status = Column(String(30), nullable=False, default="suggested", index=True)
    revision = Column(Integer, nullable=False, default=1)
    confidence = Column(Float, nullable=True)
    suggestion_json = Column(JSON, nullable=False, default=dict)
    payload_json = Column(JSON, nullable=False, default=dict)
    model_version_id = Column(Integer, ForeignKey("ml_model_versions.id", ondelete="SET NULL"), nullable=True, index=True)
    artifact_id = Column(Integer, ForeignKey("artifacts.id", ondelete="SET NULL"), nullable=True, index=True)
    confirmed_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    confirmed_at = Column(DateTime, nullable=True)
    correction_note = Column(Text, nullable=False, default="")

    dataset = relationship("MlDataset", back_populates="annotations")
    sample = relationship("MlDatasetSample")


class MlModelVersion(Base, TimestampMixin):
    """Immutable-after-publish model metadata and evaluation gate."""

    __tablename__ = "ml_model_versions"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "paradigm", "model_key", "version_label",
            name="uq_ml_model_version_key",
        ),
    )

    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    experiment_id = Column(Integer, ForeignKey("experiments.id", ondelete="SET NULL"), nullable=True, index=True)
    paradigm = Column(String(20), nullable=False, index=True)
    model_key = Column(String(100), nullable=False)
    version_label = Column(String(80), nullable=False)
    model_type = Column(String(80), nullable=False)
    runtime_id = Column(String(80), nullable=False, default="builtin-cpu")
    status = Column(String(30), nullable=False, default="training", index=True)
    dataset_id = Column(Integer, ForeignKey("ml_datasets.id", ondelete="SET NULL"), nullable=True, index=True)
    training_job_id = Column(Integer, ForeignKey("analysis_jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    evaluation_job_id = Column(Integer, ForeignKey("analysis_jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    model_artifact_id = Column(Integer, ForeignKey("artifacts.id", ondelete="SET NULL"), nullable=True, index=True)
    evaluation_artifact_id = Column(Integer, ForeignKey("artifacts.id", ondelete="SET NULL"), nullable=True, index=True)
    metrics_json = Column(JSON, nullable=False, default=dict)
    manifest_json = Column(JSON, nullable=False, default=dict)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    published_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    published_at = Column(DateTime, nullable=True)
    retired_at = Column(DateTime, nullable=True)


class MlInferenceRun(Base, TimestampMixin):
    """A versioned inference request and its output Artifact."""

    __tablename__ = "ml_inference_runs"

    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    experiment_id = Column(Integer, ForeignKey("experiments.id", ondelete="CASCADE"), nullable=False, index=True)
    experiment_record_id = Column(Integer, ForeignKey("experiment_mice.id", ondelete="CASCADE"), nullable=False, index=True)
    observation_unit_id = Column(Integer, ForeignKey("observation_units.id", ondelete="CASCADE"), nullable=False, index=True)
    model_version_id = Column(Integer, ForeignKey("ml_model_versions.id", ondelete="RESTRICT"), nullable=False, index=True)
    job_id = Column(Integer, ForeignKey("analysis_jobs.id", ondelete="SET NULL"), nullable=True, index=True)
    annotation_id = Column(Integer, ForeignKey("ml_annotations.id", ondelete="SET NULL"), nullable=True, index=True)
    status = Column(String(30), nullable=False, default="queued", index=True)
    output_artifact_id = Column(Integer, ForeignKey("artifacts.id", ondelete="SET NULL"), nullable=True, index=True)
    result_json = Column(JSON, nullable=False, default=dict)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    completed_at = Column(DateTime, nullable=True)


class MlWorker(Base, TimestampMixin):
    """Registered ML worker capability snapshot."""

    __tablename__ = "ml_workers"
    __table_args__ = (
        UniqueConstraint("worker_key", name="uq_ml_worker_key"),
    )

    worker_key = Column(String(120), nullable=False)
    runtime_id = Column(String(80), nullable=False)
    runtime_version = Column(String(80), nullable=False)
    task_types = Column(JSON, nullable=False, default=list)
    capabilities_json = Column(JSON, nullable=False, default=dict)
    status = Column(String(30), nullable=False, default="online", index=True)
    last_heartbeat_at = Column(DateTime, nullable=True)
    registered_at = Column(DateTime, nullable=True)
