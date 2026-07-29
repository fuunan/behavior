"""项目级视频预处理领域模型。"""
from sqlalchemy import (
    Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text,
    UniqueConstraint,
)

from backend.app.models.base import Base, TimestampMixin


class RawRecording(Base, TimestampMixin):
    """尚未绑定小鼠或实验的原始录像。"""

    __tablename__ = "raw_recordings"

    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    original_path = Column(Text, nullable=False)
    filename = Column(String(300), nullable=False)
    relative_path = Column(Text, nullable=False, default="")
    source_kind = Column(String(30), nullable=False, default="linked")
    upload_batch_id = Column(String(40), nullable=True, index=True)
    acquisition_id = Column(
        Integer, ForeignKey("raw_acquisitions.id"), nullable=True, index=True
    )
    storage_key = Column(Text, nullable=False, default="", index=True)
    display_name = Column(String(300), nullable=False, default="")
    captured_at = Column(DateTime, nullable=True, index=True)
    notes = Column(Text, nullable=False, default="")
    tags = Column(JSON, nullable=False, default=list)
    file_size = Column(Integer, nullable=False, default=0)
    checksum = Column(String(64), nullable=False, default="")
    media_info = Column(JSON, nullable=False, default=dict)
    status = Column(String(30), nullable=False, default="registered")


class RawAcquisition(Base, TimestampMixin):
    """一次采集活动及用户确认过的技术单元到实验语义映射。"""

    __tablename__ = "raw_acquisitions"

    project_id = Column(
        Integer, ForeignKey("projects.id"), nullable=True, index=True
    )
    name = Column(String(200), nullable=False)
    paradigm = Column(String(20), nullable=False, default="")
    acquired_at = Column(DateTime, nullable=True, index=True)
    status = Column(String(30), nullable=False, default="draft")
    notes = Column(Text, nullable=False, default="")
    # rules 使用 recording_id + time_code + spatial_code 精确匹配预处理产物，
    # target 明确记录 mouse_id、slot_key、session_number、trial_number 和 role。
    assignment_rules = Column(JSON, nullable=False, default=list)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)


class PreprocessRecipe(Base, TimestampMixin):
    """可复用的非破坏性视频预处理配方。"""

    __tablename__ = "preprocess_recipes"

    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    operations = Column(JSON, nullable=False, default=list)
    materialize = Column(Boolean, nullable=False, default=False)
    schema_version = Column(String(20), nullable=False, default="1.0")


class PreprocessRun(Base, TimestampMixin):
    """一份原始录像执行一个配方的运行记录。"""

    __tablename__ = "preprocess_runs"

    recording_id = Column(Integer, ForeignKey("raw_recordings.id"), nullable=False, index=True)
    recipe_id = Column(Integer, ForeignKey("preprocess_recipes.id"), nullable=False)
    status = Column(String(30), nullable=False, default="pending")
    error_message = Column(Text, nullable=False, default="")
    provenance = Column(JSON, nullable=False, default=dict)


class PreprocessOutput(Base, TimestampMixin):
    """质控后可供分配的标准视频资产。"""

    __tablename__ = "preprocess_outputs"

    run_id = Column(Integer, ForeignKey("preprocess_runs.id"), nullable=False, index=True)
    recording_id = Column(Integer, ForeignKey("raw_recordings.id"), nullable=False, index=True)
    name = Column(String(300), nullable=False)
    file_path = Column(Text, nullable=False)
    is_virtual = Column(Boolean, nullable=False, default=True)
    transformation = Column(JSON, nullable=False, default=dict)
    media_info = Column(JSON, nullable=False, default=dict)
    checksum = Column(String(64), nullable=False, default="")
    qc_status = Column(String(30), nullable=False, default="pending")


class AssetAssignment(Base, TimestampMixin):
    """预处理产物到实验受试者的独立分配记录。"""

    __tablename__ = "asset_assignments"
    __table_args__ = (
        UniqueConstraint(
            "output_id", "experiment_id", "mouse_id", "role", "phase", "trial",
            name="uq_output_experiment_subject_role",
        ),
    )

    output_id = Column(Integer, ForeignKey("preprocess_outputs.id"), nullable=False, index=True)
    experiment_id = Column(Integer, ForeignKey("experiments.id"), nullable=False, index=True)
    mouse_id = Column(Integer, ForeignKey("mice.id"), nullable=True, index=True)
    experiment_record_id = Column(
        Integer, ForeignKey("experiment_mice.id"), nullable=True, index=True
    )
    observation_unit_id = Column(
        Integer, ForeignKey("observation_units.id"), nullable=True, index=True
    )
    slot_key = Column(String(50), nullable=False, default="")
    session_number = Column(Integer, nullable=True)
    trial_number = Column(Integer, nullable=True)
    assigned_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    assignment_note = Column(Text, nullable=False, default="")
    role = Column(String(30), nullable=False, default="focal")
    phase = Column(String(50), nullable=False, default="")
    trial = Column(String(50), nullable=False, default="")
    status = Column(String(30), nullable=False, default="assigned")
