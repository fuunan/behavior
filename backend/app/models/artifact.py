"""Immutable file artifact registry models used by the R4.2 shadow registry."""
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger, CheckConstraint, Column, DateTime, ForeignKey, Integer, JSON, String,
    Text, UniqueConstraint,
)

from backend.app.models.base import Base, TimestampMixin


class Artifact(Base, TimestampMixin):
    __tablename__ = "artifacts"
    __table_args__ = (
        UniqueConstraint("artifact_uid", name="uq_artifacts_artifact_uid"),
        UniqueConstraint("storage_backend", "storage_key", name="uq_artifacts_backend_key"),
        CheckConstraint(
            "(storage_backend = 'external' AND storage_key IS NULL AND external_uri IS NOT NULL AND length(external_uri) > 0) OR "
            "(storage_backend != 'external' AND storage_key IS NOT NULL AND length(storage_key) > 0 AND external_uri IS NULL)",
            name="ck_artifacts_managed_xor_external",
        ),
        CheckConstraint(
            "status != 'ready' OR storage_backend = 'external' OR "
            "(storage_key IS NOT NULL AND length(sha256) = 64 AND byte_size >= 0)",
            name="ck_artifacts_ready_metadata",
        ),
    )

    artifact_uid = Column(String(36), nullable=False, default=lambda: str(uuid.uuid4()))
    artifact_type = Column(String(80), nullable=False)
    status = Column(String(30), nullable=False, default="pending")
    schema_name = Column(String(120), nullable=False, default="")
    schema_version = Column(String(40), nullable=False, default="")
    storage_backend = Column(String(40), nullable=False, default="local")
    storage_key = Column(Text, nullable=True)
    external_uri = Column(Text, nullable=True)
    sha256 = Column(String(64), nullable=True)
    byte_size = Column(BigInteger, nullable=True)
    mime_type = Column(String(255), nullable=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    experiment_id = Column(Integer, ForeignKey("experiments.id", ondelete="SET NULL"), nullable=True)
    experiment_record_id = Column(Integer, ForeignKey("experiment_mice.id", ondelete="SET NULL"), nullable=True)
    code_version = Column(String(100), nullable=True)
    algorithm_version = Column(String(100), nullable=True)
    model_version = Column(String(100), nullable=True)
    parameters_json = Column(JSON, nullable=False, default=dict)
    provenance_json = Column(JSON, nullable=False, default=dict)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    invalidated_at = Column(DateTime, nullable=True)
    invalidation_reason = Column(Text, nullable=True)


class ArtifactBinding(Base, TimestampMixin):
    __tablename__ = "artifact_bindings"
    __table_args__ = (
        CheckConstraint(
            "(CASE WHEN preprocess_output_id IS NOT NULL THEN 1 ELSE 0 END + "
            "CASE WHEN observation_unit_id IS NOT NULL THEN 1 ELSE 0 END + "
            "CASE WHEN analysis_result_id IS NOT NULL THEN 1 ELSE 0 END + "
            "CASE WHEN figure_artifact_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="ck_artifact_bindings_exactly_one_subject",
        ),
    )
    artifact_id = Column(Integer, ForeignKey("artifacts.id", ondelete="CASCADE"), nullable=False)
    relation_type = Column(String(40), nullable=False)
    preprocess_output_id = Column(Integer, ForeignKey("preprocess_outputs.id", ondelete="CASCADE"), nullable=True)
    observation_unit_id = Column(Integer, ForeignKey("observation_units.id", ondelete="CASCADE"), nullable=True)
    analysis_result_id = Column(Integer, ForeignKey("analysis_results.id", ondelete="CASCADE"), nullable=True)
    figure_artifact_id = Column(Integer, ForeignKey("figure_artifacts.id", ondelete="CASCADE"), nullable=True)


class ArtifactLineage(Base, TimestampMixin):
    __tablename__ = "artifact_lineage"
    __table_args__ = (
        UniqueConstraint("parent_artifact_id", "child_artifact_id", "relation_type", name="uq_artifact_lineage_edge"),
        CheckConstraint("parent_artifact_id != child_artifact_id", name="ck_artifact_lineage_not_self"),
    )
    parent_artifact_id = Column(Integer, ForeignKey("artifacts.id", ondelete="CASCADE"), nullable=False)
    child_artifact_id = Column(Integer, ForeignKey("artifacts.id", ondelete="CASCADE"), nullable=False)
    relation_type = Column(String(40), nullable=False)
