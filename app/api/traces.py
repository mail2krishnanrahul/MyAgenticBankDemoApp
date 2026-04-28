"""Decision trace query API."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.decision_trace import DecisionTrace

router = APIRouter()


@router.get("/traces")
async def list_traces(workflow_run_id: str = None, limit: int = 50, db: AsyncSession = Depends(get_db)):
    stmt = select(DecisionTrace).order_by(desc(DecisionTrace.created_at)).limit(limit)
    if workflow_run_id:
        stmt = stmt.where(DecisionTrace.workflow_run_id == workflow_run_id)
    result = await db.execute(stmt)
    traces = result.scalars().all()
    return [_trace_to_dict(t) for t in traces]


@router.get("/traces/{trace_id}")
async def get_trace(trace_id: str, db: AsyncSession = Depends(get_db)):
    stmt = select(DecisionTrace).where(DecisionTrace.id == trace_id)
    result = await db.execute(stmt)
    trace = result.scalar_one_or_none()
    if not trace:
        raise HTTPException(404, "Trace not found")
    return _trace_to_dict(trace, full=True)


def _trace_to_dict(t: DecisionTrace, full: bool = False) -> dict:
    data = {
        "id": t.id,
        "agent_name": t.agent_name,
        "agent_layer": t.agent_layer,
        "policy_key": t.policy_key,
        "decision": t.decision,
        "confidence": t.confidence,
        "escalated": t.escalated,
        "validated": t.validated,
        "validation_result": t.validation_result,
        "duration_ms": t.duration_ms,
        "tokens_used": t.llm_tokens_used,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "workflow_run_id": t.workflow_run_id,
    }
    if full:
        data["reasoning"] = t.reasoning
        data["inputs"] = t.inputs
        data["output"] = t.output
        data["escalation_reason"] = t.escalation_reason
        data["tool_calls"] = t.tool_calls or []
    return data
