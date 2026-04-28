"""Workflow trigger and status API endpoints."""
import json
import uuid
import asyncio
import anthropic
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import select, desc, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db, AsyncSessionLocal
from app.models.workflow import WorkflowRun, WorkflowStep
from app.models.customer import Customer
from app.models.loan_application import LoanApplication, LoanDocument

router = APIRouter()


class StartLoanWorkflowRequest(BaseModel):
    scenario_id: str


class StartKYCWorkflowRequest(BaseModel):
    customer_id: str


@router.post("/workflows/loan")
async def start_loan_workflow(
    request: StartLoanWorkflowRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Trigger a loan origination workflow. Returns run_id immediately; agents run in background."""
    scenarios_path = Path("mock_data/loan_scenarios.json")
    with open(scenarios_path) as f:
        scenarios = json.load(f)

    scenario = next((s for s in scenarios if s["scenario_id"] == request.scenario_id), None)
    if not scenario:
        raise HTTPException(404, f"Scenario {request.scenario_id} not found")
    if scenario.get("workflow_type") == "KYC_SCREENING":
        raise HTTPException(400, "This is a KYC scenario — use /workflows/kyc")

    # Fetch customer
    result = await db.execute(select(Customer).where(Customer.id == scenario["customer_id"]))
    customer = result.scalar_one_or_none()
    if not customer:
        raise HTTPException(404, f"Customer {scenario['customer_id']} not found")

    customer_dict = {
        "id": customer.id, "full_name": customer.full_name,
        "date_of_birth": customer.date_of_birth, "nationality": customer.nationality,
        "id_type": customer.id_type, "id_number": customer.id_number,
        "email": customer.email, "employer": customer.employer,
        "employment_status": customer.employment_status, "annual_income": customer.annual_income,
        "credit_score": customer.credit_score, "pep_flag": customer.pep_flag,
        "sanctions_flag": customer.sanctions_flag, "aml_risk_score": customer.aml_risk_score,
        "risk_profile": customer.risk_profile, "address": customer.address,
        "transaction_profile": customer.transaction_profile or {},
        "date_of_birth": customer.date_of_birth,
    }

    # Create loan application
    loan_data = scenario["loan"]
    run_id = str(uuid.uuid4())
    application = LoanApplication(
        customer_id=customer.id,
        product_type=loan_data["product_type"],
        loan_amount=loan_data["loan_amount"],
        loan_term_months=loan_data["loan_term_months"],
        purpose=loan_data["purpose"],
        property_value=loan_data.get("property_value"),
        status="IN_REVIEW",
    )
    db.add(application)
    await db.flush()

    docs_data = _build_mock_documents(scenario["documents"], application.id, customer_dict)
    for doc in docs_data:
        db.add(LoanDocument(**doc))

    # Create WorkflowRun immediately — so polling never returns 404
    workflow_run = WorkflowRun(
        id=run_id,
        workflow_type="LOAN_ORIGINATION",
        status="RUNNING",
        customer_id=customer.id,
        application_id=application.id,
        context_snapshot={"scenario": scenario["scenario_id"], "customer": customer.full_name},
    )
    db.add(workflow_run)
    await db.flush()
    # Commit everything before returning — background task sees it all
    await db.commit()

    loan_dict = {
        "application_id": application.id,
        "product_type": loan_data["product_type"],
        "loan_amount": loan_data["loan_amount"],
        "loan_term_months": loan_data["loan_term_months"],
        "purpose": loan_data["purpose"],
        "property_value": loan_data.get("property_value", 0),
    }

    # Schedule agents to run after response is sent
    background_tasks.add_task(
        _run_loan_background,
        run_id=run_id,
        customer_dict=customer_dict,
        loan_dict=loan_dict,
        docs_data=docs_data,
    )

    return {
        "run_id": run_id,
        "scenario": scenario["name"],
        "status": "RUNNING",
        "message": f"Workflow started — {len(docs_data)} documents, 7 agents. Poll /api/workflows/{run_id} for result.",
        "dashboard_url": f"/workflows/{run_id}",
    }


async def _run_loan_background(run_id: str, customer_dict: dict, loan_dict: dict, docs_data: list):
    """Run the full loan origination pipeline in the background."""
    from app.workflows.loan_origination import run_loan_origination
    async with AsyncSessionLocal() as db:
        try:
            await run_loan_origination(
                customer=customer_dict,
                loan=loan_dict,
                documents=docs_data,
                db=db,
                run_id=run_id,
            )
            await db.commit()
        except anthropic.AuthenticationError:
            await db.rollback()
            await _mark_workflow_failed(run_id, "AUTH_ERROR — check ANTHROPIC_API_KEY in .env")
        except Exception as e:
            await db.rollback()
            await _mark_workflow_failed(run_id, f"ERROR: {str(e)[:200]}")


async def _run_kyc_background(run_id: str, customer_dict: dict, documents: list):
    """Run the KYC screening pipeline in the background."""
    from app.workflows.kyc_screening import run_kyc_screening
    async with AsyncSessionLocal() as db:
        try:
            await run_kyc_screening(customer=customer_dict, documents=documents, db=db, run_id=run_id)
            await db.commit()
        except Exception as e:
            await db.rollback()
            await _mark_workflow_failed(run_id, f"ERROR: {str(e)[:200]}")


async def _mark_workflow_failed(run_id: str, reason: str):
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(WorkflowRun).where(WorkflowRun.id == run_id))
        wf = result.scalar_one_or_none()
        if wf:
            wf.status = "FAILED"
            wf.final_decision = reason
            wf.completed_at = datetime.utcnow()
        await db.commit()


@router.post("/workflows/kyc")
async def start_kyc_workflow(
    request: StartKYCWorkflowRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Trigger a standalone KYC screening workflow."""
    result = await db.execute(select(Customer).where(Customer.id == request.customer_id))
    customer = result.scalar_one_or_none()
    if not customer:
        raise HTTPException(404, f"Customer {request.customer_id} not found")

    customer_dict = {
        "id": customer.id, "full_name": customer.full_name,
        "date_of_birth": customer.date_of_birth, "nationality": customer.nationality,
        "id_type": customer.id_type, "id_number": customer.id_number,
        "employer": customer.employer, "employment_status": customer.employment_status,
        "annual_income": customer.annual_income, "credit_score": customer.credit_score,
        "pep_flag": customer.pep_flag, "risk_profile": customer.risk_profile,
        "address": customer.address, "transaction_profile": customer.transaction_profile or {},
        "aml_risk_score": customer.aml_risk_score,
    }
    documents = [
        {"doc_type": customer.id_type, "mrz_verified": True, "photo_match_confidence": 0.91,
         "expiry_date": "2030-01-01", "tamper_detected": False, "authenticity_confidence": 0.93}
    ]

    run_id = str(uuid.uuid4())
    workflow_run = WorkflowRun(
        id=run_id, workflow_type="KYC_SCREENING", status="RUNNING",
        customer_id=customer.id,
        context_snapshot={"customer": customer.full_name},
    )
    db.add(workflow_run)
    await db.flush()
    await db.commit()

    background_tasks.add_task(_run_kyc_background, run_id=run_id, customer_dict=customer_dict, documents=documents)

    return {"run_id": run_id, "status": "RUNNING", "message": f"KYC workflow started. Poll /api/workflows/{run_id}"}


@router.get("/workflows")
async def list_workflows(db: AsyncSession = Depends(get_db)):
    stmt = select(WorkflowRun).order_by(desc(WorkflowRun.created_at)).limit(50)
    result = await db.execute(stmt)
    runs = result.scalars().all()
    return [_run_to_dict(r) for r in runs]


@router.get("/workflows/{run_id}")
async def get_workflow(run_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(WorkflowRun).where(WorkflowRun.id == run_id)
    result = await db.execute(stmt)
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(404, "Workflow run not found")
    steps_stmt = select(WorkflowStep).where(WorkflowStep.run_id == run_id).order_by(WorkflowStep.step_order)
    steps_result = await db.execute(steps_stmt)
    steps = steps_result.scalars().all()
    return {**_run_to_dict(run), "steps": [_step_to_dict(s) for s in steps]}


@router.get("/stats")
async def get_stats(db: AsyncSession = Depends(get_db)):
    from app.models.decision_trace import DecisionTrace
    total = await db.scalar(select(func.count(WorkflowRun.id)))
    completed = await db.scalar(select(func.count(WorkflowRun.id)).where(WorkflowRun.status == "COMPLETED"))
    approved = await db.scalar(select(func.count(WorkflowRun.id)).where(WorkflowRun.final_decision == "APPROVE"))
    escalated = await db.scalar(select(func.count(WorkflowRun.id)).where(WorkflowRun.status == "ESCALATED"))
    avg_confidence = await db.scalar(select(func.avg(DecisionTrace.confidence)))
    total_traces = await db.scalar(select(func.count(DecisionTrace.id)))
    return {
        "total_workflows": total or 0, "completed_workflows": completed or 0,
        "approved": approved or 0, "escalated": escalated or 0,
        "approval_rate": round((approved or 0) / max(completed or 1, 1) * 100, 1),
        "avg_confidence": round(float(avg_confidence or 0), 2),
        "total_traces": total_traces or 0,
    }


def _run_to_dict(r: WorkflowRun) -> dict:
    return {
        "id": r.id, "workflow_type": r.workflow_type, "status": r.status,
        "customer_id": r.customer_id, "final_decision": r.final_decision,
        "total_agents_invoked": r.total_agents_invoked, "total_duration_ms": r.total_duration_ms,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
    }


def _step_to_dict(s: WorkflowStep) -> dict:
    return {
        "id": s.id, "step_order": s.step_order, "agent_name": s.agent_name,
        "agent_layer": s.agent_layer, "status": s.status, "decision": s.decision,
        "confidence": s.confidence, "duration_ms": s.duration_ms, "trace_id": s.trace_id,
        "error_message": s.error_message,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


def _build_mock_documents(doc_refs: list, application_id: str, customer: dict) -> list:
    docs = []
    for ref in doc_refs:
        if "PAYSLIP" in ref or "EMPLOYED" in ref:
            docs.append({"id": str(uuid.uuid4()), "application_id": application_id,
                "doc_type": "PAYSLIP", "doc_reference": ref, "verification_status": "PENDING",
                "mock_content": {"employer": customer.get("employer"), "employment_start_date": "2022-06-01",
                    "annual_income": customer.get("annual_income"), "pay_frequency": "FORTNIGHTLY",
                    "ytd_income_consistent": True, "superannuation_deducted": True,
                    "employer_abn_verified": True, "authenticity_confidence": 0.96}})
        elif "PASSPORT" in ref:
            docs.append({"id": str(uuid.uuid4()), "application_id": application_id,
                "doc_type": "PASSPORT", "doc_reference": ref, "verification_status": "PENDING",
                "mock_content": {"full_name": customer.get("full_name"), "date_of_birth": customer.get("date_of_birth"),
                    "nationality": customer.get("nationality"), "issue_date": "2020-03-15",
                    "expiry_date": "2030-03-15", "mrz_verified": True, "photo_match_confidence": 0.93,
                    "tamper_detected": False, "quality_score": 0.91}})
        elif "BANK_STATEMENT" in ref:
            stressed = "STRESSED" in ref
            docs.append({"id": str(uuid.uuid4()), "application_id": application_id,
                "doc_type": "BANK_STATEMENT", "doc_reference": ref, "verification_status": "PENDING",
                "mock_content": {"period_months": 3, "avg_closing_balance": 450 if stressed else 18500,
                    "salary_credits_consistent": True, "overdrawn_days": 18 if stressed else 0,
                    "dishonours": 4 if stressed else 0, "gambling_transactions": 12 if stressed else 0,
                    "authenticity_confidence": 0.94, "flags": ["FINANCIAL_STRESS", "GAMBLING_DETECTED"] if stressed else []}})
        elif "TAX_RETURN" in ref:
            docs.append({"id": str(uuid.uuid4()), "application_id": application_id,
                "doc_type": "TAX_RETURN", "doc_reference": ref, "verification_status": "PENDING",
                "mock_content": {"years_provided": 2, "ato_prefill_matched": True, "income_consistency_score": 0.82,
                    "accountant_signed": True, "authenticity_confidence": 0.87, "flags": ["VARIABLE_INCOME"],
                    "annual_income_yr1": customer.get("annual_income", 0) * 0.9,
                    "annual_income_yr2": customer.get("annual_income", 0)}})
        elif "DRIVERS_LICENCE" in ref:
            docs.append({"id": str(uuid.uuid4()), "application_id": application_id,
                "doc_type": "DRIVERS_LICENCE", "doc_reference": ref, "verification_status": "PENDING",
                "mock_content": {"full_name": customer.get("full_name"), "date_of_birth": customer.get("date_of_birth"),
                    "state": "VIC", "expiry_date": "2028-06-15", "photo_match_confidence": 0.88,
                    "tamper_detected": False, "authenticity_confidence": 0.92}})
        else:
            docs.append({"id": str(uuid.uuid4()), "application_id": application_id,
                "doc_type": "OTHER", "doc_reference": ref, "verification_status": "PENDING",
                "mock_content": {"reference": ref, "authenticity_confidence": 0.80}})
    return docs
