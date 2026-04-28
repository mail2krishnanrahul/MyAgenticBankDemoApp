"""Loan Origination Agent — Layer 2 Lending: Tool-based eligibility assessment."""
from typing import Any, Dict
from app.core.agent import BaseAgent
from app.core.tools import banking_tools as tools


class LoanOriginationAgent(BaseAgent):
    name = "LoanOriginationAgent"
    layer = "L2_LENDING"
    policy_key = "lending_policy"
    description = "Assesses loan eligibility: product match, LVR, DTI, and serviceability"

    tools = [
        {
            "name": "get_customer_profile",
            "description": "Fetch customer profile: income, employment, credit score, risk profile.",
            "input_schema": {
                "type": "object",
                "properties": {"customer_id": {"type": "string"}},
                "required": ["customer_id"],
            },
        },
        {
            "name": "get_loan_application",
            "description": "Fetch loan application details: amount, term, product type, purpose, property value.",
            "input_schema": {
                "type": "object",
                "properties": {"application_id": {"type": "string"}},
                "required": ["application_id"],
            },
        },
        {
            "name": "calculate_loan_metrics",
            "description": "Compute LVR, DTI, DSR, monthly repayment at assessment rate (actual rate + 3% buffer). Returns policy compliance check.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "loan_amount": {"type": "number", "description": "Loan amount in AUD"},
                    "property_value": {"type": "number", "description": "Property value in AUD (0 if no property)"},
                    "annual_income": {"type": "number", "description": "Annual income in AUD"},
                    "loan_term_months": {"type": "integer", "description": "Loan term in months"},
                },
                "required": ["loan_amount", "property_value", "annual_income", "loan_term_months"],
            },
        },
        {
            "name": "get_policy_threshold",
            "description": "Look up a lending policy threshold (e.g. max_lvr_home_loan, max_dti_ratio, min_credit_score).",
            "input_schema": {
                "type": "object",
                "properties": {
                    "policy_key": {"type": "string"},
                    "threshold_name": {"type": "string"},
                },
                "required": ["policy_key", "threshold_name"],
            },
        },
    ]

    def _build_task_message(self, context: Dict[str, Any]) -> str:
        customer_id = context.get("customer_id") or context.get("customer", {}).get("id")
        application_id = context.get("application_id") or context.get("loan", {}).get("application_id")
        return f"""You are the Loan Origination Agent. Assess this loan application for product eligibility.

Customer ID: {customer_id}
Application ID: {application_id}

Use your tools to:
1. Fetch the customer profile (get_customer_profile) — income, employment, credit score
2. Fetch the loan application (get_loan_application) — amount, term, property value
3. Calculate key lending metrics (calculate_loan_metrics) — LVR, DTI, DSR, monthly repayment
4. Check specific policy thresholds as needed (get_policy_threshold)

Assess: Is this loan eligible? Does it meet LVR, DTI, DSR, and credit score requirements?

Respond with JSON:
{{
  "decision": "APPROVE" | "DECLINE" | "ESCALATE",
  "confidence": 0.0-1.0,
  "reasoning": "detailed assessment referencing computed metrics and policy thresholds",
  "lvr": 0.0, "dti": 0.0, "monthly_repayment": 0.0, "dsr": 0.0,
  "product_eligible": true/false,
  "risk_band": "A" | "B" | "C" | "D" | "E",
  "flags": [], "conditions": [],
  "risk_level": "LOW" | "MEDIUM" | "HIGH",
  "escalate": true/false, "escalation_reason": null
}}"""

    async def _handle_tool_call(self, tool_name: str, tool_input: dict, context: dict, db) -> dict:
        if tool_name == "get_customer_profile":
            return await tools.get_customer_profile(tool_input["customer_id"], db)
        elif tool_name == "get_loan_application":
            return await tools.get_loan_application(tool_input["application_id"], db)
        elif tool_name == "calculate_loan_metrics":
            return await tools.calculate_loan_metrics(
                tool_input["loan_amount"], tool_input["property_value"],
                tool_input["annual_income"], tool_input["loan_term_months"],
            )
        elif tool_name == "get_policy_threshold":
            return await tools.get_policy_threshold(tool_input["policy_key"], tool_input["threshold_name"])
        return {"error": f"Unknown tool: {tool_name}"}


loan_origination_agent = LoanOriginationAgent()
