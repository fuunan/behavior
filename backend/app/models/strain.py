"""品系模型"""
from sqlalchemy import Column, String, Integer, ForeignKey, Text
from sqlalchemy.orm import relationship
from backend.app.models.base import Base, TimestampMixin


class Strain(Base, TimestampMixin):
    __tablename__ = "strains"

    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    name = Column(String(100), nullable=False)
    full_name = Column(String(200), default="")
    background = Column(String(200), default="")
    coat_color = Column(String(100), default="")
    notes = Column(Text, default="")

    organization = relationship("Organization", back_populates="strains")
