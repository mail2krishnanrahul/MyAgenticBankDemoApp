import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Float, JSON, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Identity
    full_name: Mapped[str] = mapped_column(String(200))
    date_of_birth: Mapped[str] = mapped_column(String(20))
    nationality: Mapped[str] = mapped_column(String(100))
    id_type: Mapped[str] = mapped_column(String(50))  # passport, drivers_licence
    id_number: Mapped[str] = mapped_column(String(100))

    # Contact
    email: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str] = mapped_column(String(50))
    address: Mapped[str] = mapped_column(String(500))

    # Financial profile
    employment_status: Mapped[str] = mapped_column(String(100))
    employer: Mapped[str] = mapped_column(String(200), nullable=True)
    annual_income: Mapped[float] = mapped_column(Float)
    credit_score: Mapped[int] = mapped_column(default=0)

    # KYC status
    kyc_status: Mapped[str] = mapped_column(String(50), default="PENDING")  # PENDING, PASS, FAIL, REVIEW
    kyc_risk_level: Mapped[str] = mapped_column(String(20), default="UNKNOWN")  # LOW, MEDIUM, HIGH

    # AML flags
    pep_flag: Mapped[bool] = mapped_column(Boolean, default=False)  # Politically Exposed Person
    sanctions_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    aml_risk_score: Mapped[float] = mapped_column(Float, default=0.0)

    # Transaction profile (mock behavioural data)
    transaction_profile: Mapped[dict] = mapped_column(JSON, nullable=True)

    # Metadata
    risk_profile: Mapped[str] = mapped_column(String(20), default="STANDARD")  # STANDARD, ENHANCED, HIGH_RISK
    notes: Mapped[str] = mapped_column(String(1000), nullable=True)
