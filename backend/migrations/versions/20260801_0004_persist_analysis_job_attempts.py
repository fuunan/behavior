"""persist analysis job leases and attempts

Revision ID: 20260801_0004
Revises: 20260801_0003
"""
from alembic import op
import sqlalchemy as sa


revision = "20260801_0004"
down_revision = "20260801_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("analysis_jobs", sa.Column("worker_id", sa.String(120), nullable=True))
    op.add_column("analysis_jobs", sa.Column("lease_token_hash", sa.String(64), nullable=True))
    op.add_column("analysis_jobs", sa.Column("lease_expires_at", sa.DateTime(), nullable=True))
    op.add_column("analysis_jobs", sa.Column("heartbeat_at", sa.DateTime(), nullable=True))
    op.add_column("analysis_jobs", sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("analysis_jobs", sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"))
    op.add_column("analysis_jobs", sa.Column("output_artifact_ids", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("analysis_jobs", sa.Column("checkpoint_json", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("analysis_jobs", sa.Column("started_at", sa.DateTime(), nullable=True))
    op.add_column("analysis_jobs", sa.Column("completed_at", sa.DateTime(), nullable=True))
    op.create_index("ix_analysis_jobs_lease_expires_at", "analysis_jobs", ["lease_expires_at"], unique=False)
    op.create_table(
        "analysis_job_attempts",
        sa.Column("job_id", sa.Integer(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("worker_id", sa.String(120), nullable=False),
        sa.Column("lease_token_hash", sa.String(64), nullable=False),
        sa.Column("lease_expires_at", sa.DateTime(), nullable=False),
        sa.Column("heartbeat_at", sa.DateTime(), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("current_stage", sa.String(60), nullable=False),
        sa.Column("output_artifact_ids", sa.JSON(), nullable=False),
        sa.Column("checkpoint_json", sa.JSON(), nullable=False),
        sa.Column("error_code", sa.String(80), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["job_id"], ["analysis_jobs.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("job_id", "attempt_number", name="uq_analysis_job_attempt_number"),
    )
    op.create_index("ix_analysis_job_attempts_job_id", "analysis_job_attempts", ["job_id"], unique=False)
    op.create_index("ix_analysis_job_attempts_status", "analysis_job_attempts", ["status"], unique=False)
    op.create_index("ix_analysis_job_attempts_lease_expires_at", "analysis_job_attempts", ["lease_expires_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_analysis_job_attempts_lease_expires_at", table_name="analysis_job_attempts")
    op.drop_index("ix_analysis_job_attempts_status", table_name="analysis_job_attempts")
    op.drop_index("ix_analysis_job_attempts_job_id", table_name="analysis_job_attempts")
    op.drop_table("analysis_job_attempts")
    op.drop_index("ix_analysis_jobs_lease_expires_at", table_name="analysis_jobs")
    for column in (
        "completed_at", "started_at", "checkpoint_json", "output_artifact_ids",
        "max_attempts", "cancel_requested", "heartbeat_at", "lease_expires_at",
        "lease_token_hash", "worker_id",
    ):
        op.drop_column("analysis_jobs", column)
