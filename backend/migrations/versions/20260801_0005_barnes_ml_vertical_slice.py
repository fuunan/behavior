"""add Barnes ML dataset, annotation, model and inference control records

Revision ID: 20260801_0005
Revises: 20260801_0004
"""
from alembic import op
import sqlalchemy as sa


revision = "20260801_0005"
down_revision = "20260801_0004"
branch_labels = None
depends_on = None


def _timestamps():
    return (
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
    )


def upgrade() -> None:
    op.add_column("analysis_jobs", sa.Column("job_type", sa.String(80), nullable=False, server_default="classic.analysis"))
    op.add_column("analysis_jobs", sa.Column("input_artifact_ids", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("analysis_jobs", sa.Column("parameters_snapshot", sa.JSON(), nullable=False, server_default="{}"))
    op.create_index("ix_analysis_jobs_job_type", "analysis_jobs", ["job_type"], unique=False)

    op.create_table(
        "ml_datasets",
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("experiment_id", sa.Integer(), nullable=False),
        sa.Column("experiment_record_id", sa.Integer(), nullable=False),
        sa.Column("paradigm", sa.String(20), nullable=False),
        sa.Column("dataset_key", sa.String(100), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("annotation_kind", sa.String(60), nullable=False, server_default="barnes_calibration"),
        sa.Column("status", sa.String(30), nullable=False, server_default="draft"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("source_observation_unit_ids", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("frozen_at", sa.DateTime(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["experiment_record_id"], ["experiment_mice.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("experiment_record_id", "dataset_key", "version", name="uq_ml_dataset_record_key_version"),
    )
    op.create_index("ix_ml_datasets_project_id", "ml_datasets", ["project_id"], unique=False)
    op.create_index("ix_ml_datasets_experiment_id", "ml_datasets", ["experiment_id"], unique=False)
    op.create_index("ix_ml_datasets_experiment_record_id", "ml_datasets", ["experiment_record_id"], unique=False)
    op.create_index("ix_ml_datasets_paradigm", "ml_datasets", ["paradigm"], unique=False)
    op.create_index("ix_ml_datasets_status", "ml_datasets", ["status"], unique=False)

    op.create_table(
        "ml_model_versions",
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("experiment_id", sa.Integer(), nullable=True),
        sa.Column("paradigm", sa.String(20), nullable=False),
        sa.Column("model_key", sa.String(100), nullable=False),
        sa.Column("version_label", sa.String(80), nullable=False),
        sa.Column("model_type", sa.String(80), nullable=False),
        sa.Column("runtime_id", sa.String(80), nullable=False, server_default="builtin-cpu"),
        sa.Column("status", sa.String(30), nullable=False, server_default="training"),
        sa.Column("dataset_id", sa.Integer(), nullable=True),
        sa.Column("training_job_id", sa.Integer(), nullable=True),
        sa.Column("evaluation_job_id", sa.Integer(), nullable=True),
        sa.Column("model_artifact_id", sa.Integer(), nullable=True),
        sa.Column("evaluation_artifact_id", sa.Integer(), nullable=True),
        sa.Column("metrics_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("manifest_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("published_by", sa.Integer(), nullable=True),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("retired_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["dataset_id"], ["ml_datasets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["training_job_id"], ["analysis_jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["evaluation_job_id"], ["analysis_jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["model_artifact_id"], ["artifacts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["evaluation_artifact_id"], ["artifacts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["published_by"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("project_id", "paradigm", "model_key", "version_label", name="uq_ml_model_version_key"),
    )
    op.create_index("ix_ml_model_versions_project_id", "ml_model_versions", ["project_id"], unique=False)
    op.create_index("ix_ml_model_versions_experiment_id", "ml_model_versions", ["experiment_id"], unique=False)
    op.create_index("ix_ml_model_versions_paradigm", "ml_model_versions", ["paradigm"], unique=False)
    op.create_index("ix_ml_model_versions_status", "ml_model_versions", ["status"], unique=False)
    op.create_index("ix_ml_model_versions_dataset_id", "ml_model_versions", ["dataset_id"], unique=False)
    op.create_index("ix_ml_model_versions_training_job_id", "ml_model_versions", ["training_job_id"], unique=False)
    op.create_index("ix_ml_model_versions_evaluation_job_id", "ml_model_versions", ["evaluation_job_id"], unique=False)
    op.create_index("ix_ml_model_versions_model_artifact_id", "ml_model_versions", ["model_artifact_id"], unique=False)
    op.create_index("ix_ml_model_versions_evaluation_artifact_id", "ml_model_versions", ["evaluation_artifact_id"], unique=False)

    op.create_table(
        "ml_dataset_samples",
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("observation_unit_id", sa.Integer(), nullable=False),
        sa.Column("frame_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("time_sec", sa.Float(), nullable=False, server_default="0"),
        sa.Column("source_artifact_id", sa.Integer(), nullable=True),
        sa.Column("sample_key", sa.String(180), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["dataset_id"], ["ml_datasets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["observation_unit_id"], ["observation_units.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_artifact_id"], ["artifacts.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("dataset_id", "observation_unit_id", "frame_index", name="uq_ml_dataset_sample_unit_frame"),
    )
    op.create_index("ix_ml_dataset_samples_dataset_id", "ml_dataset_samples", ["dataset_id"], unique=False)
    op.create_index("ix_ml_dataset_samples_observation_unit_id", "ml_dataset_samples", ["observation_unit_id"], unique=False)
    op.create_index("ix_ml_dataset_samples_source_artifact_id", "ml_dataset_samples", ["source_artifact_id"], unique=False)

    op.create_table(
        "ml_annotations",
        sa.Column("dataset_id", sa.Integer(), nullable=False),
        sa.Column("sample_id", sa.Integer(), nullable=False),
        sa.Column("observation_unit_id", sa.Integer(), nullable=False),
        sa.Column("annotation_kind", sa.String(60), nullable=False, server_default="barnes_calibration"),
        sa.Column("status", sa.String(30), nullable=False, server_default="suggested"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("suggestion_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("payload_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("model_version_id", sa.Integer(), nullable=True),
        sa.Column("artifact_id", sa.Integer(), nullable=True),
        sa.Column("confirmed_by", sa.Integer(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("correction_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["dataset_id"], ["ml_datasets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sample_id"], ["ml_dataset_samples.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["observation_unit_id"], ["observation_units.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["model_version_id"], ["ml_model_versions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["artifact_id"], ["artifacts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["confirmed_by"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("dataset_id", "sample_id", "revision", name="uq_ml_annotation_sample_revision"),
    )
    op.create_index("ix_ml_annotations_dataset_id", "ml_annotations", ["dataset_id"], unique=False)
    op.create_index("ix_ml_annotations_sample_id", "ml_annotations", ["sample_id"], unique=False)
    op.create_index("ix_ml_annotations_observation_unit_id", "ml_annotations", ["observation_unit_id"], unique=False)
    op.create_index("ix_ml_annotations_status", "ml_annotations", ["status"], unique=False)
    op.create_index("ix_ml_annotations_model_version_id", "ml_annotations", ["model_version_id"], unique=False)
    op.create_index("ix_ml_annotations_artifact_id", "ml_annotations", ["artifact_id"], unique=False)

    op.create_table(
        "ml_inference_runs",
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("experiment_id", sa.Integer(), nullable=False),
        sa.Column("experiment_record_id", sa.Integer(), nullable=False),
        sa.Column("observation_unit_id", sa.Integer(), nullable=False),
        sa.Column("model_version_id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.Integer(), nullable=True),
        sa.Column("annotation_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="queued"),
        sa.Column("output_artifact_id", sa.Integer(), nullable=True),
        sa.Column("result_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        *_timestamps(),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["experiment_record_id"], ["experiment_mice.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["observation_unit_id"], ["observation_units.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["model_version_id"], ["ml_model_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["job_id"], ["analysis_jobs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["annotation_id"], ["ml_annotations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["output_artifact_id"], ["artifacts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
    )
    for column in (
        "project_id", "experiment_id", "experiment_record_id", "observation_unit_id",
        "model_version_id", "job_id", "annotation_id", "output_artifact_id",
    ):
        op.create_index(f"ix_ml_inference_runs_{column}", "ml_inference_runs", [column], unique=False)
    op.create_index("ix_ml_inference_runs_status", "ml_inference_runs", ["status"], unique=False)

    op.create_table(
        "ml_workers",
        sa.Column("worker_key", sa.String(120), nullable=False),
        sa.Column("runtime_id", sa.String(80), nullable=False),
        sa.Column("runtime_version", sa.String(80), nullable=False),
        sa.Column("task_types", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("capabilities_json", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(30), nullable=False, server_default="online"),
        sa.Column("last_heartbeat_at", sa.DateTime(), nullable=True),
        sa.Column("registered_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        *_timestamps(),
        sa.UniqueConstraint("worker_key", name="uq_ml_worker_key"),
    )
    op.create_index("ix_ml_workers_status", "ml_workers", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_ml_workers_status", table_name="ml_workers")
    op.drop_table("ml_workers")
    for column in (
        "status", "output_artifact_id", "annotation_id", "job_id", "model_version_id",
        "observation_unit_id", "experiment_record_id", "experiment_id", "project_id",
    ):
        op.drop_index(f"ix_ml_inference_runs_{column}", table_name="ml_inference_runs")
    op.drop_table("ml_inference_runs")
    for index in (
        "ix_ml_annotations_artifact_id", "ix_ml_annotations_model_version_id",
        "ix_ml_annotations_status", "ix_ml_annotations_observation_unit_id",
        "ix_ml_annotations_sample_id", "ix_ml_annotations_dataset_id",
    ):
        op.drop_index(index, table_name="ml_annotations")
    op.drop_table("ml_annotations")
    for index in (
        "ix_ml_dataset_samples_source_artifact_id", "ix_ml_dataset_samples_observation_unit_id",
        "ix_ml_dataset_samples_dataset_id",
    ):
        op.drop_index(index, table_name="ml_dataset_samples")
    op.drop_table("ml_dataset_samples")
    for index in (
        "ix_ml_model_versions_evaluation_artifact_id", "ix_ml_model_versions_model_artifact_id",
        "ix_ml_model_versions_evaluation_job_id", "ix_ml_model_versions_training_job_id",
        "ix_ml_model_versions_dataset_id", "ix_ml_model_versions_status",
        "ix_ml_model_versions_paradigm", "ix_ml_model_versions_experiment_id",
        "ix_ml_model_versions_project_id",
    ):
        op.drop_index(index, table_name="ml_model_versions")
    op.drop_table("ml_model_versions")
    for index in (
        "ix_ml_datasets_status", "ix_ml_datasets_paradigm", "ix_ml_datasets_experiment_record_id",
        "ix_ml_datasets_experiment_id", "ix_ml_datasets_project_id",
    ):
        op.drop_index(index, table_name="ml_datasets")
    op.drop_table("ml_datasets")
    op.drop_index("ix_analysis_jobs_job_type", table_name="analysis_jobs")
    for column in ("parameters_snapshot", "input_artifact_ids", "job_type"):
        op.drop_column("analysis_jobs", column)
