"""KYC Screening Workflow — standalone customer onboarding check."""
import time
import uuid
from datetime import datetime
from typing import Optional

from app.core.event_bus import event_bus, AgentEvent
from app.core import policy_engine
from app.layers.layer2_domain.compliance.kyc import kyc_agent
from app.layers.layer2_domain.compliance.sanctions import sanctions_agent
from app.layers.layer2_domain.compliance.aml import aml_agent


async def run_kyc_screening(
    customer: dict,
    documents: list,
    db,
    run_id: Optional[str] = None,
) -> dict:
    """Execute standalone KYC/AML onboarding screening."""
    run_id = run_id or str(uuid.uuid4())
    start_time = time.monotonic()

    from app.models.workflow import WorkflowRun, WorkflowStep
    workflow_run = WorkflowRun(
        id=run_id,
        workflow_type="KYC_SCREENING",
        status="RUNNING",
        customer_id=customer.get("id"),
        context_snapshot={"customer_id": customer.get("id"), "customer_name": customer.get("full_name")},
    )
    db.add(workflow_run)
    await db.flush()

    await event_bus.publish(AgentEvent(
        event_type="workflow.started",
        workflow_run_id=run_id,
        agent_name="WorkflowOrchestrator",
        agent_layer="ORCHESTRATOR",
        data={"workflow_type": "KYC_SCREENING", "customer_name": customer.get("full_name")},
    ))

    for policy_key in ["kyc_policy", "aml_policy", "sanctions_policy"]:
        await policy_engine.ensure_policy_versioned(policy_key, db)

    step_order = 0
    results = {}

    async def run_step(agent, context):
        nonlocal step_order
        step_order += 1
        step_id = str(uuid.uuid4())
        step = WorkflowStep(
            id=step_id, run_id=run_id, step_order=step_order,
            agent_name=agent.name, agent_layer=agent.layer, status="RUNNING",
        )
        db.add(step)
        await db.commit()
        try:
            result = await agent.invoke(context, workflow_run_id=run_id, workflow_step_id=step_id, db=db)
            step.status = "ESCALATED" if result.escalated else "COMPLETED"
            step.decision = result.decision
            step.confidence = result.confidence
            step.duration_ms = result.duration_ms
            step.trace_id = result.trace_id
            step.completed_at = datetime.utcnow()
            await db.commit()
            return result
        except Exception as e:
            step.status = "FAILED"
            step.error_message = str(e)
            step.completed_at = datetime.utcnow()
            await db.commit()
            raise

    base_ctx = {"customer_id": customer.get("id"), "customer": customer}

    kyc_result = await run_step(kyc_agent, {**base_ctx, "existing_flags": []})
    results["kyc_result"] = kyc_result.output

    sanctions_result = await run_step(sanctions_agent, base_ctx)
    results["sanctions_result"] = sanctions_result.output

    aml_result = await run_step(aml_agent, {**base_ctx, "loan": {}})
    results["aml_result"] = aml_result.output

    # Determine overall KYC outcome
    decisions = [kyc_result.decision, sanctions_result.decision, aml_result.decision]
    if "FAIL" in decisions or "MATCH" in decisions or "DECLINE" in decisions:
        final = "FAIL"
    elif any(d in ["ESCALATE", "POTENTIAL_MATCH"] for d in decisions):
        final = "ESCALATE"
    else:
        final = "PASS"

    total_ms = int((time.monotonic() - start_time) * 1000)
    workflow_run.status = "COMPLETED"
    workflow_run.final_decision = final
    workflow_run.total_agents_invoked = step_order
    workflow_run.total_duration_ms = total_ms
    workflow_run.completed_at = datetime.utcnow()

    # Update customer KYC status
    from app.models.customer import Customer
    from sqlalchemy import select
    cust_stmt = select(Customer).where(Customer.id == customer.get("id"))
    cust_row = await db.execute(cust_stmt)
    cust_obj = cust_row.scalar_one_or_none()
    if cust_obj:
        cust_obj.kyc_status = final
        cust_obj.kyc_risk_level = kyc_result.output.get("risk_level", "UNKNOWN")
    await db.flush()

    await event_bus.publish(AgentEvent(
        event_type="workflow.completed",
        workflow_run_id=run_id,
        agent_name="WorkflowOrchestrator",
        agent_layer="ORCHESTRATOR",
        data={"final_decision": final, "duration_ms": total_ms},
    ))

    return {"run_id": run_id, "final_decision": final, "results": results, "duration_ms": total_ms}
