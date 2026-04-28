"""Validator Agent — Layer 5 Second Line: Tool-based policy compliance validation."""
from typing import Any, Dict
from app.core.agent import BaseAgent
from app.core.tools import banking_tools as tools


class ValidatorAgent(BaseAgent):
    name = "ValidatorAgent"
    layer = "L5_GOVERNANCE"
    policy_key = "lending_policy"
    description = "Second-line: validates domain agent decisions against policy baseline"

    tools = [
        {
            "name": "get_workflow_traces",
            "description": "Fetch all decision traces from a workflow run for independent review.",
            "input_schema": {
                "type": "object",
                "properties": {"workflow_run_id": {"type": "string"}},
                "required": ["workflow_run_id"],
            },
        },
        {
            "name": "get_policy_threshold",
            "description": "Look up a specific policy threshold to verify an agent applied it correctly.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "policy_key": {"type": "string"},
                    "threshold_name": {"type": "string"},
                },
                "required": ["policy_key", "threshold_name"],
            },
        },
        {
            "name": "check_threshold_compliance",
            "description": "Check if a specific metric value complies with a policy threshold.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "metric_name": {"type": "string"},
                    "value": {"type": "number"},
                    "policy_key": {"type": "string"},
                    "threshold_name": {"type": "string"},
                },
                "required": ["metric_name", "value", "policy_key", "threshold_name"],
            },
        },
    ]

    def _build_task_message(self, context: Dict[str, Any]) -> str:
        workflow_run_id = context.get("workflow_run_id")
        final_decision = context.get("final_decision", "UNKNOWN")

        return f"""You are the independent second-line Validator Agent. Review this workflow for policy compliance.

Workflow Run ID: {workflow_run_id}
Final Workflow Decision: {final_decision}

Use your tools to:
1. Fetch all decision traces from the workflow (get_workflow_traces)
2. For each agent, check that policy thresholds were applied correctly (get_policy_threshold, check_threshold_compliance)
3. Verify the final decision is defensible under the applicable policies

For each trace, assess:
- Was the agent's reasoning consistent with its policy?
- Were thresholds applied correctly (LVR ≤ 80%, DTI ≤ 6x, credit score ≥ 580, etc.)?
- Is the confidence score appropriate given the evidence?
- Should escalation have been triggered?

Respond with JSON:
{{
  "result": "COMPLIANT" | "NON_COMPLIANT" | "FLAGGED",
  "confidence": 0.0-1.0,
  "reasoning": "detailed validation analysis",
  "per_agent_validation": [{{"agent_name": "...", "trace_id": "...", "validation_result": "...", "issues": [], "threshold_applied_correctly": true}}],
  "issues_found": [],
  "policy_gaps_identified": [],
  "final_decision_compliant": true,
  "recommendation": "...",
  "flags": [],
  "escalate": false, "escalation_reason": null,
  "risk_level": "LOW" | "MEDIUM" | "HIGH",
  "decision": "COMPLIANT" | "NON_COMPLIANT" | "FLAGGED"
}}"""

    async def _handle_tool_call(self, tool_name: str, tool_input: dict, context: dict, db) -> dict:
        if tool_name == "get_workflow_traces":
            return await tools.get_workflow_traces(tool_input["workflow_run_id"], db)
        elif tool_name == "get_policy_threshold":
            return await tools.get_policy_threshold(tool_input["policy_key"], tool_input["threshold_name"])
        elif tool_name == "check_threshold_compliance":
            return await tools.check_threshold_compliance(
                tool_input["metric_name"], tool_input["value"],
                tool_input["policy_key"], tool_input["threshold_name"],
            )
        return {"error": f"Unknown tool: {tool_name}"}


validator_agent = ValidatorAgent()
