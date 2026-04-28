"""
Loan Origination Workflow Orchestrator.

Coordinates the full 7-agent pipeline:
L1: LoanAdvisorAgent (CX)
L2: LoanOriginationAgent → DocumentVerificationAgent → CreditAssessmentAgent
    → KYCAgent → SanctionsAgent → AMLAgent
L5: ValidatorAgent (async, after pipeline completes)
"""
import asyncio
import time
import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from app.core.event_bus import event_bus, AgentEvent
from app.core import policy_engine
from app.layers.layer2_domain.lending.origination import loan_origination_agent
from app.layers.layer2_domain.lending.document_verify import document_verification_agent
from app.layers.layer2_domain.lending.credit_assess import credit_assessment_agent
from app.layers.layer2_domain.compliance.kyc import kyc_agent
from app.layers.layer2_domain.compliance.sanctions import sanctions_agent
from app.layers.layer2_domain.compliance.aml import aml_agent
from app.layers.layer1_cx.loan_advisor import loan_advisor_agent
from app.layers.layer5_governance.validator import validator_agent


async def run_loan_origination(
    customer: dict,
    loan: dict,
    documents: list,
    db,
    run_id: Optional[str] = None,
) -> dict:
    """
    Execute the full loan origination workflow.
    Returns a result dict with final decision and all intermediate results.
    """
    run_id = run_id or str(uuid.uuid4())
    start_time = time.monotonic()

    # Create WorkflowRun record
    from app.models.workflow import WorkflowRun, WorkflowStep
    workflow_run = WorkflowRun(
        id=run_id,
        workflow_type="LOAN_ORIGINATION",
        status="RUNNING",
        customer_id=customer.get("id"),
        application_id=loan.get("application_id"),
        context_snapshot={"customer_id": customer.get("id"), "loan_amount": loan.get("loan_amount")},
    )
    db.add(workflow_run)
    await db.flush()

    # Announce workflow start
    await event_bus.publish(AgentEvent(
        event_type="workflow.started",
        workflow_run_id=run_id,
        agent_name="WorkflowOrchestrator",
        agent_layer="ORCHESTRATOR",
        data={
            "workflow_type": "LOAN_ORIGINATION",
            "customer_name": customer.get("full_name"),
            "loan_amount": loan.get("loan_amount"),
            "product_type": loan.get("product_type"),
        },
    ))

    # Ensure policies are versioned
    for policy_key in ["lending_policy", "kyc_policy", "aml_policy", "sanctions_policy"]:
        await policy_engine.ensure_policy_versioned(policy_key, db)

    results = {}
    step_order = 0

    async def run_step(agent, context, step_name):
        nonlocal step_order
        step_order += 1
        step_id = str(uuid.uuid4())

        step = WorkflowStep(
            id=step_id,
            run_id=run_id,
            step_order=step_order,
            agent_name=agent.name,
            agent_layer=agent.layer,
            status="RUNNING",
        )
        db.add(step)
        await db.commit()  # commit immediately so dashboard can see RUNNING step

        t0 = time.monotonic()
        try:
            result = await agent.invoke(context, workflow_run_id=run_id, workflow_step_id=step_id, db=db)
            step.status = "ESCALATED" if result.escalated else "COMPLETED"
            step.decision = result.decision
            step.confidence = result.confidence
            step.duration_ms = result.duration_ms
            step.trace_id = result.trace_id
            step.completed_at = datetime.utcnow()
            await db.commit()  # commit after each agent so step appears in dashboard live
            return result
        except Exception as e:
            step.status = "FAILED"
            step.error_message = str(e)
            step.completed_at = datetime.utcnow()
            await db.commit()
            raise

    # Common IDs passed to all agents — they use tools to fetch the rest
    customer_id = customer.get("id")
    application_id = loan.get("application_id")
    base_ctx = {"customer_id": customer_id, "application_id": application_id, "customer": customer, "loan": loan}

    # ─── STEP 1: Loan Origination ─────────────────────────────────────────
    orig_result = await run_step(loan_origination_agent, base_ctx, "origination")
    results["origination_result"] = orig_result.output

    # ─── STEP 2: Document Verification ───────────────────────────────────
    doc_result = await run_step(document_verification_agent, base_ctx, "document_verify")
    results["doc_verification_result"] = doc_result.output

    # ─── STEP 3: KYC ──────────────────────────────────────────────────────
    kyc_context = {**base_ctx, "existing_flags": orig_result.output.get("flags", [])}
    kyc_result = await run_step(kyc_agent, kyc_context, "kyc")
    results["kyc_result"] = kyc_result.output

    # ─── STEP 4: Sanctions Screening ─────────────────────────────────────
    sanctions_result = await run_step(sanctions_agent, base_ctx, "sanctions")
    results["sanctions_result"] = sanctions_result.output

    # ─── STEP 5: AML ──────────────────────────────────────────────────────
    aml_result = await run_step(aml_agent, base_ctx, "aml")
    results["aml_result"] = aml_result.output

    # ─── STEP 6: Credit Assessment ────────────────────────────────────────
    # Pass prior results so agent can reference them in its task message
    credit_context = {
        **base_ctx,
        "origination_result": orig_result.output,
        "doc_verification_result": doc_result.output,
    }
    credit_result = await run_step(credit_assessment_agent, credit_context, "credit_assess")
    results["credit_result"] = credit_result.output

    # ─── STEP 7: Final CX Decision (LoanAdvisorAgent) ─────────────────────
    # Advisor uses get_workflow_step_results tool to pull all prior decisions from DB
    advisor_context = {**base_ctx, "workflow_run_id": run_id}
    advisor_result = await run_step(loan_advisor_agent, advisor_context, "loan_advisor")
    results["final_result"] = advisor_result.output

    final_decision = advisor_result.decision
    total_duration_ms = int((time.monotonic() - start_time) * 1000)

    # ─── Update WorkflowRun ────────────────────────────────────────────────
    workflow_run.status = "ESCALATED" if advisor_result.escalated else "COMPLETED"
    workflow_run.final_decision = final_decision
    workflow_run.total_agents_invoked = step_order
    workflow_run.total_duration_ms = total_duration_ms
    workflow_run.completed_at = datetime.utcnow()
    await db.flush()

    # ─── Update LoanApplication ────────────────────────────────────────────
    if loan.get("application_id"):
        from app.models.loan_application import LoanApplication
        from sqlalchemy import select
        app_stmt = select(LoanApplication).where(LoanApplication.id == loan["application_id"])
        app_result_row = await db.execute(app_stmt)
        app_obj = app_result_row.scalar_one_or_none()
        if app_obj:
            app_obj.status = workflow_run.status
            app_obj.final_decision = final_decision
            app_obj.decision_reason = advisor_result.output.get("customer_explanation", "")
            app_obj.decision_at = datetime.utcnow()
            credit_out = results.get("credit_result", {})
            app_obj.credit_score_assessed = credit_out.get("credit_score_used", customer.get("credit_score", 0))
            app_obj.risk_band = credit_out.get("risk_band")
            orig_out = results.get("origination_result", {})
            app_obj.lvr = orig_out.get("lvr")
            app_obj.dti = orig_out.get("dti")
            app_obj.monthly_repayment = orig_out.get("monthly_repayment")
            await db.flush()

    # ─── Announce workflow completion ──────────────────────────────────────
    await event_bus.publish(AgentEvent(
        event_type="workflow.completed",
        workflow_run_id=run_id,
        agent_name="WorkflowOrchestrator",
        agent_layer="ORCHESTRATOR",
        data={
            "final_decision": final_decision,
            "total_steps": step_order,
            "duration_ms": total_duration_ms,
            "escalated": advisor_result.escalated,
        },
    ))

    # ─── STEP 8: Second-line Validation (async, doesn't block response) ───
    asyncio.create_task(_run_validation(run_id, results, final_decision, db))

    return {
        "run_id": run_id,
        "final_decision": final_decision,
        "customer_explanation": advisor_result.output.get("customer_explanation", ""),
        "confidence": advisor_result.confidence,
        "conditions": advisor_result.output.get("conditions", []),
        "next_steps": advisor_result.output.get("next_steps", []),
        "risk_summary": advisor_result.output.get("risk_summary", {}),
        "total_duration_ms": total_duration_ms,
        "agents_invoked": step_order,
    }


async def _run_validation(run_id: str, results: dict, final_decision: str, db):
    """Background task: run second-line validation after workflow completes."""
    await asyncio.sleep(1)  # slight delay to ensure DB writes are flushed

    try:
        from app.models.decision_trace import DecisionTrace
        from app.models.governance import ValidationRecord
        from sqlalchemy import select
        from app.database import AsyncSessionLocal

        async with AsyncSessionLocal() as session:
            # Validator now uses tools to fetch traces — just pass workflow_run_id
            validation_context = {
                "workflow_run_id": run_id,
                "final_decision": final_decision,
            }

            val_result = await validator_agent.invoke(
                validation_context,
                workflow_run_id=run_id,
                db=session,
            )

            # Store one validation record per trace in this workflow
            stmt = select(DecisionTrace).where(DecisionTrace.workflow_run_id == run_id)
            result = await session.execute(stmt)
            traces = result.scalars().all()

            for trace in traces:
                val_record = ValidationRecord(
                    trace_id=trace.id,
                    workflow_run_id=run_id,
                    validator_reasoning=val_result.reasoning,
                    result=val_result.output.get("result", val_result.decision),
                    confidence=val_result.confidence,
                    issues_found=val_result.output.get("issues_found", []),
                )
                session.add(val_record)
                trace.validated = True
                trace.validation_result = val_result.output.get("result", val_result.decision)

            await session.commit()

            await event_bus.publish(AgentEvent(
                event_type="governance.validated",
                workflow_run_id=run_id,
                agent_name="ValidatorAgent",
                agent_layer="L5_GOVERNANCE",
                data={
                    "validation_result": val_result.decision,
                    "issues_found": val_result.output.get("issues_found", []),
                    "confidence": val_result.confidence,
                },
            ))
    except Exception as e:
        await event_bus.publish(AgentEvent(
            event_type="governance.validation_failed",
            workflow_run_id=run_id,
            agent_name="ValidatorAgent",
            agent_layer="L5_GOVERNANCE",
            data={"error": str(e)},
        ))
