import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Float, JSON, Boolean, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class DecisionTrace(Base):
    """Immutable audit record of every agent decision. The core of the governance framework."""
    __tablename__ = "decision_traces"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Context
    workflow_run_id: Mapped[str] = mapped_column(String, ForeignKey("workflow_runs.id"), nullable=True)
    workflow_step_id: Mapped[str] = mapped_column(String, ForeignKey("workflow_steps.id"), nullable=True)

    # Agent identity
    agent_name: Mapped[str] = mapped_column(String(100))
    agent_layer: Mapped[str] = mapped_column(String(50))  # L1_CX, L2_DOMAIN, L5_GOVERNANCE

    # Policy
    policy_key: Mapped[str] = mapped_column(String(100))
    policy_version_id: Mapped[str] = mapped_column(String, ForeignKey("policy_versions.id"), nullable=True)

    # Inputs passed to agent
    inputs: Mapped[dict] = mapped_column(JSON)

    # LLM response
    reasoning: Mapped[str] = mapped_column(Text)  # full chain-of-thought
    confidence: Mapped[float] = mapped_column(Float)  # 0.0 - 1.0

    # Decision
    decision: Mapped[str] = mapped_column(String(50))  # APPROVE, DECLINE, ESCALATE, PASS, FAIL, FLAG
    output: Mapped[dict] = mapped_column(JSON)  # full structured output

    # Escalation
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    escalation_reason: Mapped[str] = mapped_column(Text, nullable=True)

    # Governance
    validated: Mapped[bool] = mapped_column(Boolean, default=False)
    validation_result: Mapped[str] = mapped_column(String(50), nullable=True)  # COMPLIANT, NON_COMPLIANT, FLAGGED
    audited: Mapped[bool] = mapped_column(Boolean, default=False)
    llm_tokens_used: Mapped[int] = mapped_column(default=0)
    duration_ms: Mapped[int] = mapped_column(default=0)
    tool_calls: Mapped[list] = mapped_column(JSON, nullable=True)  # [{tool, input, result, iteration}]
