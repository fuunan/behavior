"""Per-mouse experiment result curation before cohort statistics."""
from sqlalchemy import Column, ForeignKey, Integer, JSON, String, Text, UniqueConstraint

from backend.app.models.base import Base, TimestampMixin


class MouseParadigmResultProfile(Base, TimestampMixin):
    """A reproducible rule for turning complete experiment records into one result.

    Barnes training days/trials remain inside one ExperimentMouse record.  This
    profile only combines separate, complete executions of the whole paradigm.
    """

    __tablename__ = "mouse_paradigm_result_profiles"
    __table_args__ = (
        UniqueConstraint("mouse_id", "paradigm", name="uq_mouse_paradigm_result_profile"),
    )

    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    mouse_id = Column(Integer, ForeignKey("mice.id"), nullable=False, index=True)
    paradigm = Column(String(10), nullable=False, index=True)
    record_semantics = Column(String(30), nullable=False, default="replicate")
    aggregation_method = Column(String(30), nullable=False, default="latest")
    included_record_ids = Column(JSON, nullable=False, default=list)
    excluded_record_ids = Column(JSON, nullable=False, default=list)
    source_analysis_ids = Column(JSON, nullable=False, default=list)
    aggregated_metrics = Column(JSON, nullable=False, default=dict)
    status = Column(String(20), nullable=False, default="ready")
    notes = Column(Text, nullable=False, default="")

