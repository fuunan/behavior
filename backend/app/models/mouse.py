"""小鼠模型"""
from sqlalchemy import Column, String, Integer, ForeignKey, Date, JSON, UniqueConstraint
from sqlalchemy.orm import relationship
from backend.app.models.base import Base, TimestampMixin


class Mouse(Base, TimestampMixin):
    __tablename__ = "mice"
    __table_args__ = (
        UniqueConstraint("project_id", "mouse_id", name="uq_mouse_project_label"),
    )

    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    mouse_id = Column(String(100), nullable=False, index=True)  # 用户可见的鼠ID
    ear_tag = Column(String(50), default="")
    strain_id = Column(Integer, ForeignKey("strains.id"), nullable=True)
    strain_name = Column(String(100), default="")  # 冗余存储方便查询
    sex = Column(String(1), default="")  # M / F
    genotype = Column(String(20), default="")  # WT / HET / KO / HOM
    birth_date = Column(Date, nullable=True)
    wean_date = Column(Date, nullable=True)
    cage_id = Column(String(50), default="")
    sire_id = Column(Integer, ForeignKey("mice.id"), nullable=True)
    dam_id = Column(Integer, ForeignKey("mice.id"), nullable=True)
    status = Column(String(20), default="active")  # active / breeding / sacrificed / died
    extra_data = Column(JSON, default=dict)  # 用户自定义字段

    project = relationship("Project", back_populates="mice")
    strain = relationship("Strain")
    life_events = relationship("LifeEvent", back_populates="mouse", lazy="selectin", cascade="all, delete-orphan")
    experiment_mice = relationship("ExperimentMouse", back_populates="mouse", lazy="selectin")


class LifeEvent(Base, TimestampMixin):
    __tablename__ = "life_events"

    mouse_id = Column(Integer, ForeignKey("mice.id"), nullable=False)
    event_date = Column(Date, nullable=False)
    event_type = Column(String(50), nullable=False)  # 出生 / 离乳 / 基因鉴定 / 进入实验 / 处死
    detail = Column(String(500), default="")

    mouse = relationship("Mouse", back_populates="life_events")
