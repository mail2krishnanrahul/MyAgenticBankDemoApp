"""Loan Advisor Agent — Layer 1 CX: Tool-based synthesis and final decision."""
from typing import Any, Dict
from app.core.agent import BaseAgent
from app.core.tools import banking_tools as tools


class LoanAdvisorAgent(BaseAgent):
    name = "LoanAdvisorAgent"
    layer = "L1_CX"
    policy_key = "lending_policy"
    description = "Customer Experience orchestrator — synthesises all assessments into final decision"

    tools = [
        {
            "name": "get_customer_profile",
            "description": "Fetch the customer profile for the final decision summary.",
            "input_schema": {
                "type": "object",
                "properties": {"customer_id": {"type": "string"}},
                "required": ["customer_id"],
            },
        },
        {
            "name": "get_loan_application",
            "description": "Fetch the loan application details.",
            "input_schema": {
                "type": "object",
                "properties": {"application_id": {"type": "string"}},
                "required": ["application_id"],
            },
        },
        {
            "name": "get_workflow_step_results",
            "description": "Fetch summarised decisions from ALL prior agents in this workflow run.",
            "input_schema": {
                "type": "object",
                "properties": {"workflow_run_id": {"type": "string"}},
                "required": ["workflow_run_id"],
            },
        },
    ]

    def _build_task_message(self, context: Dict[str, Any]) -> str:
        customer_id = context.get("customer_id") or context.get("customer", {}).get("id")
        application_id = context.get("application_id") or context.get("loan", {}).get("application_id")
        workflow_run_id = context.get("workflow_run_id")

        return f"""You are the Loan Advisor Agent — the final decision maker in the loan origination pipeline.

Customer ID: {customer_id}
Application ID: {application_id}
Workflow Run ID: {workflow_run_id}

Use your tools to:
1. Retrieve all prior agent decisions from this workflow (get_workflow_step_results)
2. Fetch the customer profile (get_customer_profile) for the customer explanation
3. Fetch the loan application (get_loan_application) for the final decision context

Synthesise ALL agent findings holistically:
- A FAIL or MATCH from any compliance agent (KYC/Sanctions/AML) = DECLINE
- A compliance ESCALATE = ESCALATE_TO_HUMAN
- Credit concerns alone may result in DECLINE or CONDITIONAL_APPROVE
- Write a clear, plain-English customer explanation appropriate for the decision

Respond with JSON:
{{
  "decision": "APPROVE" | "DECLINE" | "ESCALATE_TO_HUMAN" | "CONDITIONAL_APPROVE",
  "confidence": 0.0-1.0,
  "reasoning": "comprehensive final reasoning across all agents",
  "customer_explanation": "clear plain-English explanation for the customer",
  "approved_amount": 0.0,
  "conditions": [],
  "next_steps": [],
  "risk_summary": {{"credit_risk": "LOW|MEDIUM|HIGH", "compliance_risk": "LOW|MEDIUM|HIGH", "overall_risk": "LOW|MEDIUM|HIGH"}},
  "flags": [],
  "escalate": false, "escalation_reason": null,
  "risk_level": "LOW" | "MEDIUM" | "HIGH"
}}"""

    async def _handle_tool_call(self, tool_name: str, tool_input: dict, context: dict, db) -> dict:
        if tool_name == "get_customer_profile":
            return await tools.get_customer_profile(tool_input["customer_id"], db)
        elif tool_name == "get_loan_application":
            return await tools.get_loan_application(tool_input["application_id"], db)
        elif tool_name == "get_workflow_step_results":
            return await tools.get_workflow_step_results(tool_input["workflow_run_id"], db)
        return {"error": f"Unknown tool: {tool_name}"}


loan_advisor_agent = LoanAdvisorAgent()
