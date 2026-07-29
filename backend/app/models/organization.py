"""组织/实验室模型"""
from sqlalchemy import Column, String
from sqlalchemy.orm import relationship
from backend.app.models.base import Base, TimestampMixin


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"

    name = Column(String(200), nullable=False)
    slug = Column(String(100), unique=True, nullable=False, index=True)
    plan_tier = Column(String(20), default="free")  # free / pro / enterprise

    users = relationship("User", back_populates="organization", lazy="selectin")
    projects = relationship("Project", back_populates="organization", lazy="selectin")
    strains = relationship("Strain", back_populates="organization", lazy="selectin")
