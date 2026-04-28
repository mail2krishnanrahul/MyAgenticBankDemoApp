import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Float, JSON, Text, ForeignKey, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class ValidationRecord(Base):
    """Second-line: ValidatorAgent assessment of a decision trace against policy baseline."""
    __tablename__ = "validation_records"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    trace_id: Mapped[str] = mapped_column(String, ForeignKey("decision_traces.id"))
    workflow_run_id: Mapped[str] = mapped_column(String, ForeignKey("workflow_runs.id"), nullable=True)

    validator_reasoning: Mapped[str] = mapped_column(Text)
    result: Mapped[str] = mapped_column(String(50))  # COMPLIANT, NON_COMPLIANT, FLAGGED
    confidence: Mapped[float] = mapped_column(Float)
    issues_found: Mapped[list] = mapped_column(JSON, default=list)
    policy_version_id: Mapped[str] = mapped_column(String, ForeignKey("policy_versions.id"), nullable=True)


class AuditFinding(Base):
    """Third-line: AuditorAgent findings from sampling and replaying decision traces."""
    __tablename__ = "audit_findings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    audit_run_id: Mapped[str] = mapped_column(String)  # groups findings from one audit run
    traces_sampled: Mapped[int] = mapped_column(default=0)
    traces_reviewed: Mapped[list] = mapped_column(JSON, default=list)  # trace IDs sampled

    severity: Mapped[str] = mapped_column(String(20))  # LOW, MEDIUM, HIGH, CRITICAL
    category: Mapped[str] = mapped_column(String(100))  # POLICY_GAP, AGENT_INCONSISTENCY, THRESHOLD_DRIFT
    title: Mapped[str] = mapped_column(String(200))
    finding: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[str] = mapped_column(Text)

    policy_key: Mapped[str] = mapped_column(String(100), nullable=True)
    policy_refinement_suggestion: Mapped[str] = mapped_column(Text, nullable=True)
    refinement_applied: Mapped[bool] = mapped_column(Boolean, default=False)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
