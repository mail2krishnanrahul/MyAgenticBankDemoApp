"""Auditor Agent — Layer 5 Third Line: Tool-based independent sampling and policy refinement."""
from typing import Any, Dict
from app.core.agent import BaseAgent
from app.core.tools import banking_tools as tools


class AuditorAgent(BaseAgent):
    name = "AuditorAgent"
    layer = "L5_GOVERNANCE"
    policy_key = "lending_policy"
    description = "Third-line: independent audit sampling with policy refinement recommendations"

    tools = [
        {
            "name": "get_recent_traces",
            "description": "Sample recent decision traces across all workflows for audit review.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "Number of traces to sample (max 50)"}
                },
                "required": ["limit"],
            },
        },
        {
            "name": "get_validation_records",
            "description": "Fetch recent second-line validation records.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "description": "Number of records to fetch"}
                },
                "required": ["limit"],
            },
        },
        {
            "name": "get_active_policies",
            "description": "Fetch the currently active policy versions.",
            "input_schema": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
        {
            "name": "calculate_audit_statistics",
            "description": "Compute aggregate statistics: approval rate, escalation rate, avg confidence, non-compliant validations.",
            "input_schema": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    ]

    def _build_task_message(self, context: Dict[str, Any]) -> str:
        return """You are the third-line independent Auditor Agent. Conduct a governance audit.

Use your tools to:
1. Sample recent decision traces (get_recent_traces with limit=20)
2. Fetch recent validation results (get_validation_records with limit=20)
3. Get active policy versions (get_active_policies)
4. Compute aggregate statistics (calculate_audit_statistics)

Analyse for:
- Decision consistency: are similar cases decided consistently?
- Threshold drift: are policy thresholds being applied correctly over time?
- Escalation calibration: are escalation triggers appropriate?
- Policy adequacy: do policies cover the cases being encountered?
- Validator effectiveness: is the second-line catching issues?

For each finding, specify severity, category, recommendation, and any policy refinement suggestion.

Respond with JSON:
{
  "decision": "NO_ACTION_REQUIRED" | "FINDINGS_REPORTED" | "URGENT_ACTION_REQUIRED",
  "confidence": 0.0-1.0,
  "reasoning": "overall audit assessment",
  "traces_reviewed": 0,
  "findings": [{"severity": "...", "category": "...", "title": "...", "finding": "...", "recommendation": "...", "policy_key": null, "policy_refinement_suggestion": null, "affected_agents": []}],
  "summary_statistics": {"approval_rate": 0.0, "escalation_rate": 0.0, "avg_confidence": 0.0, "non_compliant_validations": 0},
  "overall_governance_health": "HEALTHY" | "NEEDS_ATTENTION" | "AT_RISK",
  "flags": [],
  "escalate": false, "escalation_reason": null,
  "risk_level": "LOW" | "MEDIUM" | "HIGH"
}"""

    async def _handle_tool_call(self, tool_name: str, tool_input: dict, context: dict, db) -> dict:
        if tool_name == "get_recent_traces":
            return await tools.get_recent_traces(tool_input.get("limit", 20), db)
        elif tool_name == "get_validation_records":
            return await tools.get_validation_records(tool_input.get("limit", 20), db)
        elif tool_name == "get_active_policies":
            return await tools.get_active_policies(db)
        elif tool_name == "calculate_audit_statistics":
            return await tools.calculate_audit_statistics(db)
        return {"error": f"Unknown tool: {tool_name}"}


auditor_agent = AuditorAgent()
