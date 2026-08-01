"""add artifact registry

Revision ID: 20260801_0003
Revises: 20260730_0002
"""
from alembic import op
import sqlalchemy as sa

revision = "20260801_0003"
down_revision = "20260730_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "artifacts",
        sa.Column("artifact_uid", sa.String(36), nullable=False),
        sa.Column("artifact_type", sa.String(80), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("schema_name", sa.String(120), nullable=False),
        sa.Column("schema_version", sa.String(40), nullable=False),
        sa.Column("storage_backend", sa.String(40), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=True),
        sa.Column("external_uri", sa.Text(), nullable=True),
        sa.Column("sha256", sa.String(64), nullable=True),
        sa.Column("byte_size", sa.BigInteger(), nullable=True),
        sa.Column("mime_type", sa.String(255), nullable=True),
        sa.Column("project_id", sa.Integer(), nullable=True),
        sa.Column("experiment_id", sa.Integer(), nullable=True),
        sa.Column("experiment_record_id", sa.Integer(), nullable=True),
        sa.Column("code_version", sa.String(100), nullable=True),
        sa.Column("algorithm_version", sa.String(100), nullable=True),
        sa.Column("model_version", sa.String(100), nullable=True),
        sa.Column("parameters_json", sa.JSON(), nullable=False),
        sa.Column("provenance_json", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("invalidated_at", sa.DateTime(), nullable=True),
        sa.Column("invalidation_reason", sa.Text(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["experiment_id"], ["experiments.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["experiment_record_id"], ["experiment_mice.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("artifact_uid", name="uq_artifacts_artifact_uid"),
        sa.UniqueConstraint("storage_backend", "storage_key", name="uq_artifacts_backend_key"),
        sa.CheckConstraint("(storage_backend = 'external' AND storage_key IS NULL AND external_uri IS NOT NULL AND length(external_uri) > 0) OR (storage_backend != 'external' AND storage_key IS NOT NULL AND length(storage_key) > 0 AND external_uri IS NULL)", name="ck_artifacts_managed_xor_external"),
        sa.CheckConstraint("status != 'ready' OR storage_backend = 'external' OR (storage_key IS NOT NULL AND length(sha256) = 64 AND byte_size >= 0)", name="ck_artifacts_ready_metadata"),
    )
    op.create_table(
        "artifact_bindings",
        sa.Column("artifact_id", sa.Integer(), nullable=False), sa.Column("relation_type", sa.String(40), nullable=False),
        sa.Column("preprocess_output_id", sa.Integer()), sa.Column("observation_unit_id", sa.Integer()),
        sa.Column("analysis_result_id", sa.Integer()), sa.Column("figure_artifact_id", sa.Integer()),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False), sa.Column("updated_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["artifact_id"], ["artifacts.id"], ondelete="CASCADE"), sa.ForeignKeyConstraint(["preprocess_output_id"], ["preprocess_outputs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["observation_unit_id"], ["observation_units.id"], ondelete="CASCADE"), sa.ForeignKeyConstraint(["analysis_result_id"], ["analysis_results.id"], ondelete="CASCADE"), sa.ForeignKeyConstraint(["figure_artifact_id"], ["figure_artifacts.id"], ondelete="CASCADE"),
        sa.CheckConstraint("(CASE WHEN preprocess_output_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN observation_unit_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN analysis_result_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN figure_artifact_id IS NOT NULL THEN 1 ELSE 0 END) = 1", name="ck_artifact_bindings_exactly_one_subject"),
    )
    op.create_table(
        "artifact_lineage",
        sa.Column("parent_artifact_id", sa.Integer(), nullable=False), sa.Column("child_artifact_id", sa.Integer(), nullable=False), sa.Column("relation_type", sa.String(40), nullable=False),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True), sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False), sa.Column("updated_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["parent_artifact_id"], ["artifacts.id"], ondelete="CASCADE"), sa.ForeignKeyConstraint(["child_artifact_id"], ["artifacts.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("parent_artifact_id", "child_artifact_id", "relation_type", name="uq_artifact_lineage_edge"), sa.CheckConstraint("parent_artifact_id != child_artifact_id", name="ck_artifact_lineage_not_self"),
    )


def downgrade() -> None:
    op.drop_table("artifact_lineage")
    op.drop_table("artifact_bindings")
    op.drop_table("artifacts")
