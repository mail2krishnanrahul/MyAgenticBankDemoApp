"""
Banking Tool Implementations.

These are deterministic data-fetching functions called by agents during tool use.
The LLM decides WHICH tools to call and WHAT to conclude — the tools just return data.
All financial data is mocked; tool logic is real.
"""
import json
from pathlib import Path
from typing import Any, Dict, Optional

# ─── Mock data loaders ────────────────────────────────────────────────────────

def _sanctions_data() -> dict:
    path = Path(__file__).parent.parent.parent.parent / "mock_data" / "sanctions_list.json"
    with open(path) as f:
        return json.load(f)


def _documents_data() -> dict:
    path = Path(__file__).parent.parent.parent.parent / "mock_data" / "documents.json"
    with open(path) as f:
        return json.load(f)


# ─── Universal tools ──────────────────────────────────────────────────────────

async def get_customer_profile(customer_id: str, db) -> dict:
    """Fetch full customer profile from the customer registry."""
    from app.models.customer import Customer
    from sqlalchemy import select
    result = await db.execute(select(Customer).where(Customer.id == customer_id))
    c = result.scalar_one_or_none()
    if not c:
        return {"error": f"Customer {customer_id} not found"}
    return {
        "id": c.id,
        "full_name": c.full_name,
        "date_of_birth": c.date_of_birth,
        "nationality": c.nationality,
        "id_type": c.id_type,
        "id_number": c.id_number,
        "email": c.email,
        "phone": c.phone,
        "address": c.address,
        "employment_status": c.employment_status,
        "employer": c.employer,
        "annual_income": c.annual_income,
        "credit_score": c.credit_score,
        "pep_flag": c.pep_flag,
        "sanctions_flag": c.sanctions_flag,
        "aml_risk_score": c.aml_risk_score,
        "risk_profile": c.risk_profile,
        "kyc_status": c.kyc_status,
        "kyc_risk_level": c.kyc_risk_level,
        "transaction_profile": c.transaction_profile or {},
        "notes": c.notes,
    }


async def get_loan_application(application_id: str, db) -> dict:
    """Fetch loan application details."""
    from app.models.loan_application import LoanApplication
    from sqlalchemy import select
    result = await db.execute(select(LoanApplication).where(LoanApplication.id == application_id))
    app = result.scalar_one_or_none()
    if not app:
        return {"error": f"Application {application_id} not found"}
    return {
        "id": app.id,
        "customer_id": app.customer_id,
        "product_type": app.product_type,
        "loan_amount": app.loan_amount,
        "loan_term_months": app.loan_term_months,
        "purpose": app.purpose,
        "property_value": app.property_value,
        "status": app.status,
    }


async def get_policy_threshold(policy_key: str, threshold_name: str) -> dict:
    """Look up a specific threshold from a policy definition."""
    from app.core.policy_engine import get_policy
    try:
        policy = get_policy(policy_key)
        thresholds = policy.get("thresholds", {})
        if threshold_name in thresholds:
            return {"threshold_name": threshold_name, "value": thresholds[threshold_name], "policy": policy_key}
        # Return all thresholds if specific one not found
        return {"available_thresholds": thresholds, "requested": threshold_name, "policy": policy_key}
    except Exception as e:
        return {"error": str(e)}


# ─── Compliance tools ─────────────────────────────────────────────────────────

async def get_submitted_documents(application_id: str, db) -> dict:
    """Fetch all documents submitted for a loan application."""
    from app.models.loan_application import LoanDocument
    from sqlalchemy import select
    result = await db.execute(
        select(LoanDocument).where(LoanDocument.application_id == application_id)
    )
    docs = result.scalars().all()
    return {
        "application_id": application_id,
        "document_count": len(docs),
        "documents": [
            {
                "id": d.id,
                "doc_type": d.doc_type,
                "doc_reference": d.doc_reference,
                "content": d.mock_content,
                "verification_status": d.verification_status,
            }
            for d in docs
        ],
    }


async def verify_document(doc_type: str, doc_content: dict) -> dict:
    """
    Assess a document's validity and authenticity.
    Returns verification result with confidence and any flags.
    """
    flags = []
    confidence = doc_content.get("authenticity_confidence", 0.85)

    # Expiry check
    if "expiry_date" in doc_content:
        from datetime import date
        try:
            expiry = date.fromisoformat(doc_content["expiry_date"])
            if expiry < date.today():
                flags.append("DOCUMENT_EXPIRED")
                confidence = min(confidence, 0.3)
        except Exception:
            pass

    # Tampering
    if doc_content.get("tamper_detected"):
        flags.append("TAMPER_DETECTED")
        confidence = 0.0

    # MRZ verification for passports
    if doc_type == "PASSPORT" and not doc_content.get("mrz_verified"):
        flags.append("MRZ_UNVERIFIED")
        confidence = min(confidence, 0.5)

    # Photo match
    photo_conf = doc_content.get("photo_match_confidence", 0.9)
    if photo_conf < 0.7:
        flags.append("LOW_PHOTO_MATCH")
        confidence = min(confidence, photo_conf)

    # Bank statement specific
    if doc_type == "BANK_STATEMENT":
        if doc_content.get("overdrawn_days", 0) > 10:
            flags.append("FINANCIAL_STRESS_OVERDRAWN")
        if doc_content.get("dishonours", 0) > 2:
            flags.append("FINANCIAL_STRESS_DISHONOURS")
        if doc_content.get("gambling_transactions", 0) > 5:
            flags.append("GAMBLING_PATTERN_DETECTED")

    return {
        "doc_type": doc_type,
        "is_valid": len([f for f in flags if "EXPIRE" in f or "TAMPER" in f]) == 0,
        "confidence": confidence,
        "flags": flags,
        "photo_match": doc_content.get("photo_match_confidence"),
        "tamper_detected": doc_content.get("tamper_detected", False),
    }


async def search_sanctions_list(full_name: str, dob: Optional[str] = None, nationality: Optional[str] = None) -> dict:
    """
    Search consolidated sanctions lists for a name match.
    Applies fuzzy matching — returns exact and potential matches.
    """
    data = _sanctions_data()
    entries = data["entries"]

    name_lower = full_name.lower().strip()
    exact_matches = []
    potential_matches = []

    for entry in entries:
        entry_name = entry["name"].lower()
        aliases = [a.lower() for a in entry.get("aliases", [])]
        all_names = [entry_name] + aliases

        # Check exact/close match
        for check_name in all_names:
            similarity = _name_similarity(name_lower, check_name)

            if similarity >= 0.85:
                match_record = {
                    "list_id": entry["id"],
                    "matched_name": entry["name"],
                    "list_source": entry["list_source"],
                    "sanction_type": entry["sanction_type"],
                    "reason": entry["reason"],
                    "similarity_score": round(similarity, 2),
                }
                # Confirm with DOB if available
                if dob and entry.get("dob"):
                    if dob == entry["dob"]:
                        match_record["dob_confirmed"] = True
                        exact_matches.append(match_record)
                    else:
                        match_record["dob_confirmed"] = False
                        potential_matches.append(match_record)
                else:
                    if similarity >= 0.95:
                        exact_matches.append(match_record)
                    else:
                        potential_matches.append(match_record)
                break

    return {
        "name_searched": full_name,
        "exact_matches": exact_matches,
        "potential_matches": potential_matches,
        "total_entries_checked": len(entries),
        "lists_checked": data.get("source_lists", []),
        "is_clear": len(exact_matches) == 0 and len(potential_matches) == 0,
    }


def _name_similarity(a: str, b: str) -> float:
    """Simple token-based similarity for name matching."""
    tokens_a = set(a.split())
    tokens_b = set(b.split())
    if not tokens_a or not tokens_b:
        return 0.0
    intersection = tokens_a & tokens_b
    union = tokens_a | tokens_b
    jaccard = len(intersection) / len(union)
    # Boost for exact match
    if a == b:
        return 1.0
    # Last name match is significant
    last_a = a.split()[-1] if a.split() else ""
    last_b = b.split()[-1] if b.split() else ""
    last_match = 0.3 if last_a == last_b else 0.0
    return min(1.0, jaccard + last_match)


async def check_jurisdiction_risk(country: str) -> dict:
    """Return risk classification for a country/jurisdiction."""
    data = _sanctions_data()
    country_lower = country.lower().strip()

    high_risk = [c.lower() for c in data.get("high_risk_jurisdictions", [])]
    edd_required = [c.lower() for c in data.get("enhanced_due_diligence_jurisdictions", [])]

    # Partial match for things like "Russia (financial sector)"
    is_high_risk = any(country_lower in h or h in country_lower for h in high_risk)
    is_edd = any(country_lower in e or e in country_lower for e in edd_required)

    if is_high_risk:
        risk_level = "HIGH"
        action = "COMPREHENSIVE_SANCTIONS_APPLY"
    elif is_edd:
        risk_level = "MEDIUM"
        action = "ENHANCED_DUE_DILIGENCE_REQUIRED"
    else:
        risk_level = "LOW"
        action = "STANDARD_DUE_DILIGENCE"

    return {
        "country": country,
        "risk_level": risk_level,
        "action_required": action,
        "fatf_listed": is_high_risk or is_edd,
        "comprehensive_sanctions": is_high_risk,
    }


async def get_transaction_profile(customer_id: str, db) -> dict:
    """Fetch customer transaction profile and history."""
    customer = await get_customer_profile(customer_id, db)
    if "error" in customer:
        return customer

    tx = customer.get("transaction_profile", {})
    annual_income = customer.get("annual_income", 0)
    monthly_income = annual_income / 12

    # Derived analysis
    savings_rate = (tx.get("avg_monthly_savings", 0) / monthly_income * 100) if monthly_income > 0 else 0
    cash_intensity = tx.get("cash_transactions_monthly", 0)
    intl_intensity = tx.get("international_transfers", 0)

    return {
        "customer_id": customer_id,
        "customer_name": customer.get("full_name"),
        "annual_income": annual_income,
        "transaction_profile": tx,
        "derived_metrics": {
            "monthly_income": round(monthly_income, 2),
            "savings_rate_pct": round(savings_rate, 1),
            "cash_intensity": "HIGH" if cash_intensity > 10 else "MEDIUM" if cash_intensity > 4 else "LOW",
            "international_activity": "HIGH" if intl_intensity > 10 else "MEDIUM" if intl_intensity > 3 else "LOW",
            "overdrawn_days": tx.get("overdrawn_days", 0),
            "dishonours_12m": tx.get("dishonours_last_12months", 0),
            "has_offshore_accounts": tx.get("offshore_accounts", False),
            "complex_corporate": tx.get("complex_corporate_structure", False),
            "property_transactions_2y": tx.get("property_transactions_last_2years", 0),
            "years_banking": tx.get("years_banking", 0),
            "remittances_monthly": tx.get("remittances_monthly", 0),
        },
    }


async def analyze_transaction_patterns(customer_id: str, db) -> dict:
    """
    Detect AML transaction patterns and red flags.
    Applies standard ML typologies.
    """
    profile = await get_transaction_profile(customer_id, db)
    if "error" in profile:
        return profile

    tx = profile.get("transaction_profile", {})
    metrics = profile.get("derived_metrics", {})
    annual_income = profile.get("annual_income", 0)
    monthly_income = annual_income / 12

    flags = []
    risk_indicators = []

    # Structuring detection
    if tx.get("cash_transactions_monthly", 0) > 8:
        flags.append("HIGH_CASH_VOLUME")
        risk_indicators.append("Possible structuring — high frequency cash transactions")

    # Income vs. spend mismatch
    avg_spend = tx.get("avg_monthly_spend", 0)
    if monthly_income > 0 and avg_spend > monthly_income * 1.5:
        flags.append("SPEND_EXCEEDS_INCOME")
        risk_indicators.append(f"Monthly spend AUD {avg_spend:,.0f} exceeds income AUD {monthly_income:,.0f}")

    # Negative savings (living beyond means)
    if tx.get("avg_monthly_savings", 0) < -500:
        flags.append("PERSISTENT_NEGATIVE_SAVINGS")
        risk_indicators.append("Persistent negative savings — possible hidden income source")

    # Rapid property transactions (flipping)
    if tx.get("property_transactions_last_2years", 0) >= 3:
        flags.append("RAPID_PROPERTY_TRANSACTIONS")
        risk_indicators.append("3+ property transactions in 2 years — possible property flipping")

    # PEP + complex structure
    customer_data = await get_customer_profile(customer_id, db)
    if customer_data.get("pep_flag") and tx.get("complex_corporate_structure"):
        flags.append("PEP_WITH_COMPLEX_STRUCTURE")
        risk_indicators.append("PEP with complex corporate structure — elevated ML risk")

    # High international activity
    if metrics.get("international_activity") == "HIGH":
        flags.append("HIGH_INTERNATIONAL_TRANSFERS")
        risk_indicators.append(f"{tx.get('international_transfers', 0)} intl transfers/month")

    # Financial stress indicators
    if metrics.get("overdrawn_days", 0) > 10 or metrics.get("dishonours_12m", 0) > 2:
        flags.append("FINANCIAL_STRESS_INDICATORS")

    overall_risk = "HIGH" if len(flags) >= 3 or "PEP_WITH_COMPLEX_STRUCTURE" in flags else \
                  "MEDIUM" if len(flags) >= 1 else "LOW"

    return {
        "customer_id": customer_id,
        "aml_risk_score": customer_data.get("aml_risk_score", 0.0),
        "detected_flags": flags,
        "risk_indicators": risk_indicators,
        "overall_risk": overall_risk,
        "typologies_checked": [
            "Structuring", "Smurfing", "Loan-back", "Property flipping",
            "Income-spend mismatch", "PEP complex structure"
        ],
        "sar_recommended": overall_risk == "HIGH" and len(flags) >= 2,
    }


async def search_adverse_media(full_name: str, nationality: str) -> dict:
    """
    Mock adverse media and PEP check.
    Returns known associations and media flags from mock dataset.
    """
    # Mock adverse media database
    adverse_entries = {
        "alexandra petrov": {
            "pep": True,
            "pep_role": "Former Deputy Minister of Finance",
            "pep_country": "Russia",
            "media_hits": [
                "Named in 2024 Pandora Papers investigation",
                "Subject to EU asset freeze inquiry (ongoing)",
                "Listed in OCCRP database of oligarch-linked entities",
            ],
            "adverse_score": 0.85,
        },
        "omar hassan": {
            "pep": True,
            "pep_role": "Director of Khalifa Sovereign Investment Fund",
            "pep_country": "UAE",
            "media_hits": [
                "Linked to $2.3B sovereign fund with mixed jurisdiction exposure",
            ],
            "adverse_score": 0.55,
        },
    }

    name_lower = full_name.lower().strip()
    for key, entry in adverse_entries.items():
        if key in name_lower or name_lower in key:
            return {
                "name": full_name,
                "found": True,
                "pep_status": entry["pep"],
                "pep_role": entry.get("pep_role"),
                "pep_country": entry.get("pep_country"),
                "media_findings": entry.get("media_hits", []),
                "adverse_score": entry.get("adverse_score", 0),
                "action_required": "ENHANCED_DUE_DILIGENCE",
            }

    return {
        "name": full_name,
        "found": False,
        "pep_status": False,
        "media_findings": [],
        "adverse_score": 0.0,
        "action_required": "STANDARD_DUE_DILIGENCE",
    }


# ─── Lending tools ────────────────────────────────────────────────────────────

async def calculate_loan_metrics(
    loan_amount: float,
    property_value: float,
    annual_income: float,
    loan_term_months: int,
    assessment_rate: float = 0.095,
) -> dict:
    """
    Compute key lending metrics: LVR, DTI, DSR, monthly repayment.
    Uses assessment rate = actual rate + 3% serviceability buffer.
    """
    monthly_income = annual_income / 12

    # LVR
    lvr = (loan_amount / property_value * 100) if property_value > 0 else None

    # DTI (loan amount / annual income)
    dti = (loan_amount / annual_income) if annual_income > 0 else None

    # Monthly repayment (P&I at assessment rate)
    monthly_rate = assessment_rate / 12
    if loan_term_months > 0 and monthly_rate > 0:
        monthly_repayment = loan_amount * (
            monthly_rate * (1 + monthly_rate) ** loan_term_months
        ) / ((1 + monthly_rate) ** loan_term_months - 1)
    else:
        monthly_repayment = 0

    # DSR (debt service ratio)
    dsr = (monthly_repayment / monthly_income * 100) if monthly_income > 0 else None

    # Net surplus after repayment
    net_surplus = monthly_income - monthly_repayment

    # Policy compliance check
    policy_breaches = []
    if lvr and lvr > 80:
        policy_breaches.append(f"LVR {lvr:.1f}% exceeds 80% — LMI required or guarantor")
    if dti and dti > 6.0:
        policy_breaches.append(f"DTI {dti:.1f}x exceeds maximum 6.0x")
    if dsr and dsr > 40:
        policy_breaches.append(f"DSR {dsr:.1f}% exceeds maximum 40%")
    if net_surplus < 200:
        policy_breaches.append(f"Net monthly surplus AUD {net_surplus:.0f} below minimum AUD 200")

    return {
        "loan_amount": loan_amount,
        "property_value": property_value,
        "annual_income": annual_income,
        "monthly_income": round(monthly_income, 2),
        "loan_term_months": loan_term_months,
        "assessment_rate_pct": assessment_rate * 100,
        "lvr_pct": round(lvr, 1) if lvr else None,
        "dti_ratio": round(dti, 2) if dti else None,
        "monthly_repayment": round(monthly_repayment, 2),
        "dsr_pct": round(dsr, 1) if dsr else None,
        "net_monthly_surplus": round(net_surplus, 2),
        "lmi_required": bool(lvr and lvr > 80),
        "policy_breaches": policy_breaches,
        "within_policy": len(policy_breaches) == 0,
    }


async def get_credit_bureau_data(customer_id: str, credit_score: int, db) -> dict:
    """
    Simulate a credit bureau lookup.
    Returns enriched credit profile based on the customer's credit score.
    """
    # Derive credit profile from score
    if credit_score >= 800:
        band, risk, defaults, repayment_history = "EXCELLENT", "VERY_LOW", 0, "100% on-time"
    elif credit_score >= 720:
        band, risk, defaults, repayment_history = "VERY_GOOD", "LOW", 0, "98% on-time"
    elif credit_score >= 650:
        band, risk, defaults, repayment_history = "GOOD", "LOW_MEDIUM", 0, "95% on-time"
    elif credit_score >= 580:
        band, risk, defaults, repayment_history = "FAIR", "MEDIUM", 1, "88% on-time, 1 default cleared"
    elif credit_score >= 500:
        band, risk, defaults, repayment_history = "POOR", "HIGH", 2, "75% on-time, recent default"
    else:
        band, risk, defaults, repayment_history = "VERY_POOR", "VERY_HIGH", 3, "Multiple defaults, possible bankruptcy"

    customer = await get_customer_profile(customer_id, db)

    return {
        "customer_id": customer_id,
        "credit_score": credit_score,
        "credit_band": band,
        "risk_classification": risk,
        "defaults_last_5_years": defaults,
        "repayment_history": repayment_history,
        "credit_enquiries_last_6m": 2 if credit_score < 650 else 1,
        "existing_credit_facilities": [
            {"type": "Credit Card", "limit": 8000, "balance": 2400} if credit_score > 600 else
            {"type": "Personal Loan", "limit": 15000, "balance": 14200}
        ],
        "bankruptcy_history": credit_score < 500,
        "policy_minimum_met": credit_score >= 580,
        "employment_verification": customer.get("employment_status"),
        "income_verification": f"AUD {customer.get('annual_income', 0):,.0f} per annum",
    }


async def check_income_consistency(
    stated_income: float,
    doc_income: float,
    employment_status: str,
) -> dict:
    """Cross-check stated income against documented income."""
    if stated_income <= 0:
        return {"consistent": False, "variance_pct": 100, "flags": ["ZERO_STATED_INCOME"]}

    variance_pct = abs(stated_income - doc_income) / stated_income * 100
    flags = []

    if variance_pct > 25:
        flags.append(f"INCOME_VARIANCE_{variance_pct:.0f}_PCT")
    if employment_status == "SELF_EMPLOYED" and variance_pct > 15:
        flags.append("SELF_EMPLOYED_INCOME_VARIATION")
    if doc_income < stated_income * 0.75:
        flags.append("DOCUMENTED_INCOME_SIGNIFICANTLY_LOWER")

    return {
        "stated_income": stated_income,
        "documented_income": doc_income,
        "variance_pct": round(variance_pct, 1),
        "consistent": variance_pct <= 15,
        "acceptable": variance_pct <= 25,
        "flags": flags,
        "verified_income": min(stated_income, doc_income),
    }


async def assess_financial_stress(customer_id: str, db) -> dict:
    """Assess financial stress indicators from banking history."""
    profile = await get_transaction_profile(customer_id, db)
    metrics = profile.get("derived_metrics", {})
    tx = profile.get("transaction_profile", {})

    stress_indicators = []
    stress_score = 0

    overdrawn = metrics.get("overdrawn_days", 0)
    dishonours = metrics.get("dishonours_12m", 0)

    if overdrawn > 20:
        stress_indicators.append(f"Overdrawn {overdrawn} days in last 90")
        stress_score += 3
    elif overdrawn > 10:
        stress_indicators.append(f"Overdrawn {overdrawn} days in last 90")
        stress_score += 2
    elif overdrawn > 0:
        stress_indicators.append(f"Occasional overdraft ({overdrawn} days)")
        stress_score += 1

    if dishonours > 3:
        stress_indicators.append(f"{dishonours} dishonoured payments in 12 months")
        stress_score += 3
    elif dishonours > 0:
        stress_indicators.append(f"{dishonours} dishonoured payment(s) in 12 months")
        stress_score += dishonours

    gambling = tx.get("gambling_transactions", 0)
    if gambling > 10:
        stress_indicators.append(f"Significant gambling pattern: {gambling} transactions")
        stress_score += 2
    elif gambling > 4:
        stress_indicators.append(f"Moderate gambling: {gambling} transactions")
        stress_score += 1

    savings = tx.get("avg_monthly_savings", 0)
    if savings < 0:
        stress_indicators.append(f"Negative average monthly savings: AUD {savings:,.0f}")
        stress_score += 2

    stress_level = "HIGH" if stress_score >= 5 else "MEDIUM" if stress_score >= 2 else "LOW"

    return {
        "customer_id": customer_id,
        "stress_score": stress_score,
        "stress_level": stress_level,
        "indicators": stress_indicators,
        "overdrawn_days": overdrawn,
        "dishonours_12m": dishonours,
        "gambling_transactions": gambling,
        "avg_monthly_savings": savings,
        "lending_risk_flag": stress_level in ["MEDIUM", "HIGH"],
    }


# ─── Governance tools ─────────────────────────────────────────────────────────

async def get_workflow_traces(workflow_run_id: str, db) -> dict:
    """Fetch all decision traces for a workflow run."""
    from app.models.decision_trace import DecisionTrace
    from sqlalchemy import select
    result = await db.execute(
        select(DecisionTrace)
        .where(DecisionTrace.workflow_run_id == workflow_run_id)
        .order_by(DecisionTrace.created_at)
    )
    traces = result.scalars().all()
    return {
        "workflow_run_id": workflow_run_id,
        "trace_count": len(traces),
        "traces": [
            {
                "id": t.id,
                "agent_name": t.agent_name,
                "agent_layer": t.agent_layer,
                "policy_key": t.policy_key,
                "decision": t.decision,
                "confidence": t.confidence,
                "reasoning": (t.reasoning or "")[:600],
                "flags": t.output.get("flags", []) if t.output else [],
                "escalated": t.escalated,
                "escalation_reason": t.escalation_reason,
                "validated": t.validated,
                "validation_result": t.validation_result,
                "duration_ms": t.duration_ms,
            }
            for t in traces
        ],
    }


async def get_recent_traces(limit: int, db) -> dict:
    """Fetch recent decision traces across all workflows for audit sampling."""
    from app.models.decision_trace import DecisionTrace
    from sqlalchemy import select, desc
    result = await db.execute(
        select(DecisionTrace)
        .order_by(desc(DecisionTrace.created_at))
        .limit(min(limit, 50))
    )
    traces = result.scalars().all()
    return {
        "trace_count": len(traces),
        "traces": [
            {
                "id": t.id,
                "agent_name": t.agent_name,
                "policy_key": t.policy_key,
                "decision": t.decision,
                "confidence": t.confidence,
                "reasoning_excerpt": (t.reasoning or "")[:400],
                "flags": t.output.get("flags", []) if t.output else [],
                "escalated": t.escalated,
                "validated": t.validated,
                "validation_result": t.validation_result,
            }
            for t in traces
        ],
    }


async def get_validation_records(limit: int, db) -> dict:
    """Fetch recent second-line validation records."""
    from app.models.governance import ValidationRecord
    from sqlalchemy import select, desc
    result = await db.execute(
        select(ValidationRecord).order_by(desc(ValidationRecord.created_at)).limit(min(limit, 30))
    )
    records = result.scalars().all()
    return {
        "count": len(records),
        "records": [
            {
                "trace_id": r.trace_id,
                "result": r.result,
                "confidence": r.confidence,
                "issues_found": r.issues_found,
            }
            for r in records
        ],
    }


async def get_active_policies(db) -> dict:
    """Fetch active policy versions."""
    from app.models.policy import PolicyVersion
    from sqlalchemy import select
    result = await db.execute(select(PolicyVersion).where(PolicyVersion.is_active == True))
    policies = result.scalars().all()
    return {
        "count": len(policies),
        "policies": [
            {
                "policy_key": p.policy_key,
                "version": p.version,
                "change_summary": p.change_summary,
            }
            for p in policies
        ],
    }


async def calculate_audit_statistics(db) -> dict:
    """Compute aggregate statistics over all workflow runs and traces."""
    from app.models.workflow import WorkflowRun
    from app.models.decision_trace import DecisionTrace
    from app.models.governance import ValidationRecord
    from sqlalchemy import select, func

    total_workflows = await db.scalar(select(func.count(WorkflowRun.id)))
    approved = await db.scalar(
        select(func.count(WorkflowRun.id)).where(WorkflowRun.final_decision == "APPROVE")
    )
    escalated = await db.scalar(
        select(func.count(WorkflowRun.id)).where(WorkflowRun.status == "ESCALATED")
    )
    declined = await db.scalar(
        select(func.count(WorkflowRun.id)).where(WorkflowRun.final_decision == "DECLINE")
    )
    avg_conf = await db.scalar(select(func.avg(DecisionTrace.confidence)))
    non_compliant = await db.scalar(
        select(func.count(ValidationRecord.id)).where(ValidationRecord.result != "COMPLIANT")
    )
    total_traces = await db.scalar(select(func.count(DecisionTrace.id)))

    return {
        "total_workflows": total_workflows or 0,
        "approved": approved or 0,
        "declined": declined or 0,
        "escalated": escalated or 0,
        "approval_rate_pct": round((approved or 0) / max(total_workflows or 1, 1) * 100, 1),
        "escalation_rate_pct": round((escalated or 0) / max(total_workflows or 1, 1) * 100, 1),
        "avg_agent_confidence": round(float(avg_conf or 0), 2),
        "total_decision_traces": total_traces or 0,
        "non_compliant_validations": non_compliant or 0,
    }


async def get_workflow_step_results(workflow_run_id: str, db) -> dict:
    """Fetch summarised results from all workflow steps for final synthesis."""
    traces = await get_workflow_traces(workflow_run_id, db)
    summary = {}
    for t in traces.get("traces", []):
        summary[t["agent_name"]] = {
            "decision": t["decision"],
            "confidence": t["confidence"],
            "flags": t["flags"],
            "escalated": t["escalated"],
            "reasoning_excerpt": t["reasoning"][:300],
        }
    return {"workflow_run_id": workflow_run_id, "agent_results": summary}


async def check_threshold_compliance(metric_name: str, value: float, policy_key: str, threshold_name: str) -> dict:
    """Check if a metric value complies with a policy threshold."""
    threshold_data = await get_policy_threshold(policy_key, threshold_name)
    threshold_raw = threshold_data.get("value", "")

    # Try to extract numeric threshold
    import re
    numbers = re.findall(r"[\d.]+", str(threshold_raw))
    if not numbers:
        return {"metric": metric_name, "value": value, "threshold": threshold_raw, "compliant": None, "note": "Non-numeric threshold"}

    threshold_val = float(numbers[0])
    # Determine direction from threshold name
    is_max = any(k in threshold_name.lower() for k in ["max", "limit", "ceiling"])
    is_min = any(k in threshold_name.lower() for k in ["min", "floor", "minimum"])

    if is_max:
        compliant = value <= threshold_val
    elif is_min:
        compliant = value >= threshold_val
    else:
        compliant = value <= threshold_val  # default: treat as max

    return {
        "metric": metric_name,
        "value": value,
        "threshold_name": threshold_name,
        "threshold_value": threshold_val,
        "threshold_raw": threshold_raw,
        "compliant": compliant,
        "breach_amount": round(value - threshold_val, 2) if not compliant else 0,
    }
