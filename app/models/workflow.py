import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, JSON, Integer, ForeignKey, Float, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class WorkflowRun(Base):
    """A single end-to-end workflow execution (e.g., one loan application processed)."""
    __tablename__ = "workflow_runs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)

    workflow_type: Mapped[str] = mapped_column(String(50))  # LOAN_ORIGINATION, KYC_SCREENING
    status: Mapped[str] = mapped_column(String(50), default="RUNNING")
    # RUNNING → COMPLETED / FAILED / ESCALATED

    customer_id: Mapped[str] = mapped_column(String, ForeignKey("customers.id"), nullable=True)
    application_id: Mapped[str] = mapped_column(String, ForeignKey("loan_applications.id"), nullable=True)

    final_decision: Mapped[str] = mapped_column(String(50), nullable=True)
    total_agents_invoked: Mapped[int] = mapped_column(Integer, default=0)
    total_duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    context_snapshot: Mapped[dict] = mapped_column(JSON, nullable=True)  # initial context passed to workflow

    steps: Mapped[list] = relationship("WorkflowStep", back_populates="run", order_by="WorkflowStep.step_order", lazy="select")


class WorkflowStep(Base):
    """Individual agent invocation within a workflow run."""
    __tablename__ = "workflow_steps"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)

    run_id: Mapped[str] = mapped_column(String, ForeignKey("workflow_runs.id"))
    step_order: Mapped[int] = mapped_column(Integer)
    agent_name: Mapped[str] = mapped_column(String(100))
    agent_layer: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(50), default="PENDING")
    # PENDING → RUNNING → COMPLETED / FAILED / ESCALATED

    decision: Mapped[str] = mapped_column(String(50), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    trace_id: Mapped[str] = mapped_column(String, nullable=True)  # FK to decision_traces
    error_message: Mapped[str] = mapped_column(Text, nullable=True)

    run: Mapped["WorkflowRun"] = relationship("WorkflowRun", back_populates="steps")
