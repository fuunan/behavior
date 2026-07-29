"""实验批次、逐鼠实验记录、分析结果与流水线运行模型。"""
from sqlalchemy import Column, String, Integer, ForeignKey, DateTime, JSON, Text, Date, UniqueConstraint
from sqlalchemy.orm import relationship
from backend.app.models.base import Base, TimestampMixin


class Experiment(Base, TimestampMixin):
    __tablename__ = "experiments"

    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    name = Column(String(200), nullable=False)
    paradigm = Column(String(10), nullable=False, index=True)  # OF / NOR / EPM / 3CT / BARNES
    experiment_date = Column(Date, nullable=True)
    status = Column(String(20), default="pending")  # pending/imported/calibrated/review_pending/completed/failed
    params = Column(JSON, default=dict)  # {"total_min": 10, "arena_width_cm": 40}
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    project = relationship("Project", back_populates="experiments")
    experiment_mice = relationship("ExperimentMouse", back_populates="experiment", lazy="selectin", cascade="all, delete-orphan")
    files = relationship("ExperimentFile", back_populates="experiment", lazy="selectin", cascade="all, delete-orphan")
    analysis_results = relationship("AnalysisResult", back_populates="experiment", lazy="selectin", cascade="all, delete-orphan")
    pipeline_runs = relationship("PipelineRun", back_populates="experiment", lazy="selectin", cascade="all, delete-orphan")


class ExperimentMouse(Base, TimestampMixin):
    """一只小鼠参加一次实验的纵向档案记录。

    Experiment 表示一次可包含多只小鼠的实验批次；本表才是归档到单只
    小鼠名下的实验记录。这样既保留多鼠同录视频的批次语义，也能正确
    表达同一只小鼠的多次重复测量。
    """

    __tablename__ = "experiment_mice"
    __table_args__ = (
        UniqueConstraint("experiment_id", "mouse_id", name="uq_experiment_mouse"),
    )

    experiment_id = Column(Integer, ForeignKey("experiments.id"), nullable=False)
    mouse_id = Column(Integer, ForeignKey("mice.id"), nullable=False)
    performed_at = Column(DateTime, nullable=True, index=True)
    repeat_number = Column(Integer, nullable=True)
    quadrant = Column(Integer, nullable=True)  # 象限号 1-4
    status = Column(String(20), default="pending")  # pending / split / tracked / analyzed
    notes = Column(Text, nullable=False, default="")
    extra_data = Column(JSON, nullable=False, default=dict)

    experiment = relationship("Experiment", back_populates="experiment_mice")
    mouse = relationship("Mouse", back_populates="experiment_mice")
    observation_units = relationship(
        "ObservationUnit",
        back_populates="experiment_record",
        lazy="selectin",
        cascade="all, delete-orphan",
    )


class ObservationUnit(Base, TimestampMixin):
    """用户确认后归入逐鼠实验记录的标准观测单元。"""

    __tablename__ = "observation_units"
    __table_args__ = (
        UniqueConstraint(
            "experiment_record_id", "slot_key", "source_kind", "source_ref",
            "role", name="uq_observation_record_slot_source_role",
        ),
    )

    experiment_record_id = Column(
        Integer, ForeignKey("experiment_mice.id"), nullable=False, index=True
    )
    experiment_id = Column(
        Integer, ForeignKey("experiments.id"), nullable=False, index=True
    )
    mouse_id = Column(Integer, ForeignKey("mice.id"), nullable=False, index=True)
    slot_key = Column(String(50), nullable=False, index=True)
    session_number = Column(Integer, nullable=True)
    trial_number = Column(Integer, nullable=True)
    role = Column(String(30), nullable=False, default="focal")
    source_kind = Column(String(30), nullable=False)
    source_ref = Column(String(200), nullable=False)
    preprocess_output_id = Column(
        Integer, ForeignKey("preprocess_outputs.id"), nullable=True, index=True
    )
    assigned_by = Column(
        Integer, ForeignKey("users.id"), nullable=True, index=True
    )
    status = Column(String(30), nullable=False, default="assigned")
    assignment_note = Column(Text, nullable=False, default="")
    metadata_json = Column(JSON, nullable=False, default=dict)

    experiment_record = relationship(
        "ExperimentMouse", back_populates="observation_units"
    )


class ExperimentFile(Base, TimestampMixin):
    __tablename__ = "experiment_files"

    experiment_id = Column(Integer, ForeignKey("experiments.id"), nullable=False)
    mouse_id = Column(Integer, ForeignKey("mice.id"), nullable=True)
    file_type = Column(String(50), nullable=False)  # video / tracking_csv / background / calibration / analyzed_all / route_png / heatmap_png
    file_path = Column(String(500), nullable=False)
    file_size = Column(Integer, default=0)

    experiment = relationship("Experiment", back_populates="files")


class AnalysisResult(Base, TimestampMixin):
    __tablename__ = "analysis_results"

    experiment_id = Column(Integer, ForeignKey("experiments.id"), nullable=False)
    mouse_id = Column(Integer, ForeignKey("mice.id"), nullable=False)
    experiment_record_id = Column(
        Integer, ForeignKey("experiment_mice.id"), nullable=True, index=True
    )
    paradigm = Column(String(10), nullable=False)
    observation_unit_ids = Column(JSON, nullable=False, default=list)
    analysis_revision = Column(Integer, nullable=False, default=1)
    indicators = Column(JSON, default=dict)  # {"total_dist": 1234.5, "velocity": 5.67, ...}

    experiment = relationship("Experiment", back_populates="analysis_results")


class PipelineRun(Base, TimestampMixin):
    __tablename__ = "pipeline_runs"

    experiment_id = Column(Integer, ForeignKey("experiments.id"), nullable=False)
    step = Column(String(30), nullable=False)  # split / track / analyze / aggregate / export
    status = Column(String(20), default="pending")  # pending / running / completed / failed
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    error_message = Column(Text, nullable=True)
    worker_id = Column(String(100), nullable=True)

    experiment = relationship("Experiment", back_populates="pipeline_runs")
