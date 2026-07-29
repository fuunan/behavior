"""用户模型"""
from sqlalchemy import Column, String, Integer, ForeignKey, DateTime, Boolean
from sqlalchemy.orm import relationship
from backend.app.models.base import Base, TimestampMixin


class User(Base, TimestampMixin):
    __tablename__ = "users"

    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    display_name = Column(String(100), nullable=False)
    org_id = Column(Integer, ForeignKey("organizations.id"), nullable=True)
    role = Column(String(20), default="researcher")  # owner / admin / researcher / viewer
    is_active = Column(Boolean, default=True)

    organization = relationship("Organization", back_populates="users")
    api_tokens = relationship("ApiToken", back_populates="user", lazy="selectin")


class ApiToken(Base, TimestampMixin):
    __tablename__ = "api_tokens"

    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(100), nullable=False)
    token_hash = Column(String(255), nullable=False, unique=True)
    scopes = Column(String(500), default="")
    expires_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="api_tokens")
