"""Governance API — validation records, audit findings, policy versions."""
import asyncio
from fastapi import APIRouter, Depends
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.governance import ValidationRecord, AuditFinding
from app.models.policy import PolicyVersion

router = APIRouter()


@router.get("/governance/validations")
async def list_validations(limit: int = 50, db: AsyncSession = Depends(get_db)):
    stmt = select(ValidationRecord).order_by(desc(ValidationRecord.created_at)).limit(limit)
    result = await db.execute(stmt)
    records = result.scalars().all()
    return [
        {
            "id": r.id,
            "trace_id": r.trace_id,
            "workflow_run_id": r.workflow_run_id,
            "result": r.result,
            "confidence": r.confidence,
            "issues_found": r.issues_found,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in records
    ]


@router.get("/governance/findings")
async def list_findings(resolved: bool = False, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(AuditFinding)
        .where(AuditFinding.resolved == resolved)
        .order_by(desc(AuditFinding.created_at))
        .limit(50)
    )
    result = await db.execute(stmt)
    findings = result.scalars().all()
    return [_finding_to_dict(f) for f in findings]


@router.get("/governance/policies")
async def list_policies(db: AsyncSession = Depends(get_db)):
    stmt = select(PolicyVersion).order_by(desc(PolicyVersion.created_at)).limit(100)
    result = await db.execute(stmt)
    versions = result.scalars().all()
    return [
        {
            "id": v.id,
            "policy_key": v.policy_key,
            "version": v.version,
            "is_active": v.is_active,
            "change_summary": v.change_summary,
            "changed_by": v.changed_by,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in versions
    ]


@router.get("/governance/policies/{policy_key}")
async def get_policy_detail(policy_key: str, db: AsyncSession = Depends(get_db)):
    stmt = (
        select(PolicyVersion)
        .where(PolicyVersion.policy_key == policy_key)
        .where(PolicyVersion.is_active == True)
        .order_by(desc(PolicyVersion.version))
        .limit(1)
    )
    result = await db.execute(stmt)
    version = result.scalar_one_or_none()
    if not version:
        return {"error": "Policy not yet loaded — run a workflow first"}
    return {
        "id": version.id,
        "policy_key": version.policy_key,
        "version": version.version,
        "yaml_content": version.yaml_content,
        "compiled_prompt": version.compiled_prompt,
        "is_active": version.is_active,
        "change_summary": version.change_summary,
        "created_at": version.created_at.isoformat() if version.created_at else None,
    }


@router.post("/governance/audit")
async def trigger_audit(db: AsyncSession = Depends(get_db)):
    """Trigger an on-demand third-line audit of recent traces."""
    from app.models.decision_trace import DecisionTrace
    from app.models.governance import ValidationRecord
    from app.models.policy import PolicyVersion
    from app.layers.layer5_governance.auditor import auditor_agent
    import uuid

    # Sample recent traces
    trace_stmt = select(DecisionTrace).order_by(desc(DecisionTrace.created_at)).limit(20)
    trace_result = await db.execute(trace_stmt)
    traces = trace_result.scalars().all()

    if not traces:
        return {"message": "No traces available to audit"}

    trace_summaries = [
        {
            "trace_id": t.id,
            "agent_name": t.agent_name,
            "decision": t.decision,
            "confidence": t.confidence,
            "reasoning_excerpt": (t.reasoning or "")[:300],
            "flags": t.output.get("flags", []) if t.output else [],
            "escalated": t.escalated,
            "validated": t.validated,
            "validation_result": t.validation_result,
        }
        for t in traces
    ]

    # Collect validations
    val_stmt = select(ValidationRecord).order_by(desc(ValidationRecord.created_at)).limit(20)
    val_result = await db.execute(val_stmt)
    validations = val_result.scalars().all()
    val_summaries = [
        {"result": v.result, "confidence": v.confidence, "issues": v.issues_found}
        for v in validations
    ]

    # Active policies
    pol_stmt = select(PolicyVersion).where(PolicyVersion.is_active == True)
    pol_result = await db.execute(pol_stmt)
    policies = pol_result.scalars().all()
    pol_summaries = [
        {"policy_key": p.policy_key, "version": p.version, "change_summary": p.change_summary}
        for p in policies
    ]

    audit_run_id = str(uuid.uuid4())
    audit_context = {
        "sampled_traces": trace_summaries,
        "sampled_validations": val_summaries,
        "audit_period": f"Last {len(traces)} traces",
        "policy_versions": pol_summaries,
    }

    audit_result = await auditor_agent.invoke(audit_context, db=db)

    # Persist findings
    findings_data = audit_result.output.get("findings", [])
    saved_findings = []
    for f in findings_data:
        finding = AuditFinding(
            audit_run_id=audit_run_id,
            traces_sampled=len(traces),
            traces_reviewed=[t.id for t in traces],
            severity=f.get("severity", "LOW"),
            category=f.get("category", "OTHER"),
            title=f.get("title", "Untitled Finding"),
            finding=f.get("finding", ""),
            recommendation=f.get("recommendation", ""),
            policy_key=f.get("policy_key"),
            policy_refinement_suggestion=f.get("policy_refinement_suggestion"),
        )
        db.add(finding)
        saved_findings.append(_finding_to_dict(finding))

    await db.flush()

    return {
        "audit_run_id": audit_run_id,
        "traces_sampled": len(traces),
        "overall_health": audit_result.output.get("overall_governance_health", "UNKNOWN"),
        "findings_count": len(findings_data),
        "findings": saved_findings,
        "summary": audit_result.output.get("summary_statistics", {}),
    }


def _finding_to_dict(f: AuditFinding) -> dict:
    return {
        "id": f.id,
        "audit_run_id": f.audit_run_id,
        "severity": f.severity,
        "category": f.category,
        "title": f.title,
        "finding": f.finding,
        "recommendation": f.recommendation,
        "policy_key": f.policy_key,
        "policy_refinement_suggestion": f.policy_refinement_suggestion,
        "refinement_applied": f.refinement_applied,
        "resolved": f.resolved,
        "created_at": f.created_at.isoformat() if f.created_at else None,
    }
