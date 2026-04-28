import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Text, Boolean, Integer
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class PolicyVersion(Base):
    """Versioned, immutable snapshots of policy definitions and their compiled system prompts."""
    __tablename__ = "policy_versions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    policy_key: Mapped[str] = mapped_column(String(100))  # e.g. "lending_policy", "kyc_policy"
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    yaml_content: Mapped[str] = mapped_column(Text)  # raw YAML source
    compiled_prompt: Mapped[str] = mapped_column(Text)  # system prompt sent to LLM
    change_summary: Mapped[str] = mapped_column(String(500), nullable=True)  # what changed
    changed_by: Mapped[str] = mapped_column(String(100), default="system")  # system or auditor
