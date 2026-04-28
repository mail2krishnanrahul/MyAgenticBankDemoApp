import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Float, JSON, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import Base


class LoanApplication(Base):
    __tablename__ = "loan_applications"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    customer_id: Mapped[str] = mapped_column(String, ForeignKey("customers.id"))

    # Loan details
    product_type: Mapped[str] = mapped_column(String(50))  # HOME_LOAN, PERSONAL_LOAN, CAR_LOAN
    loan_amount: Mapped[float] = mapped_column(Float)
    loan_term_months: Mapped[int] = mapped_column(Integer)
    purpose: Mapped[str] = mapped_column(Text)
    property_value: Mapped[float] = mapped_column(Float, nullable=True)  # for home loans

    # Computed metrics
    lvr: Mapped[float] = mapped_column(Float, nullable=True)  # Loan to Value Ratio
    dti: Mapped[float] = mapped_column(Float, nullable=True)  # Debt to Income Ratio
    monthly_repayment: Mapped[float] = mapped_column(Float, nullable=True)

    # Status flow
    status: Mapped[str] = mapped_column(String(50), default="SUBMITTED")
    # SUBMITTED → IN_REVIEW → APPROVED / DECLINED / ESCALATED

    final_decision: Mapped[str] = mapped_column(String(50), nullable=True)
    decision_reason: Mapped[str] = mapped_column(Text, nullable=True)
    decision_at: Mapped[datetime] = mapped_column(DateTime, nullable=True)

    # Agent assessment scores
    credit_score_assessed: Mapped[int] = mapped_column(Integer, nullable=True)
    risk_band: Mapped[str] = mapped_column(String(20), nullable=True)  # A, B, C, D, E

    documents: Mapped[list] = relationship("LoanDocument", back_populates="application", lazy="select")


class LoanDocument(Base):
    __tablename__ = "loan_documents"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    application_id: Mapped[str] = mapped_column(String, ForeignKey("loan_applications.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    doc_type: Mapped[str] = mapped_column(String(50))  # PASSPORT, PAYSLIP, BANK_STATEMENT, TAX_RETURN
    doc_reference: Mapped[str] = mapped_column(String(200))
    mock_content: Mapped[dict] = mapped_column(JSON)  # simulated extracted content
    verification_status: Mapped[str] = mapped_column(String(50), default="PENDING")
    verification_confidence: Mapped[float] = mapped_column(Float, nullable=True)
    verification_notes: Mapped[str] = mapped_column(String(500), nullable=True)

    application: Mapped["LoanApplication"] = relationship("LoanApplication", back_populates="documents")
