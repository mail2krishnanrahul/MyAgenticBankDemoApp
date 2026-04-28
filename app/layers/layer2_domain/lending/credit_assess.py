"""Credit Assessment Agent — Layer 2 Lending: Tool-based comprehensive credit risk scoring."""
from typing import Any, Dict
from app.core.agent import BaseAgent
from app.core.tools import banking_tools as tools


class CreditAssessmentAgent(BaseAgent):
    name = "CreditAssessmentAgent"
    layer = "L2_LENDING"
    policy_key = "lending_policy"
    description = "Comprehensive credit risk assessment: scoring, risk band, conditions"

    tools = [
        {
            "name": "get_customer_profile",
            "description": "Fetch customer profile including credit score, employment, and financial history.",
            "input_schema": {
                "type": "object",
                "properties": {"customer_id": {"type": "string"}},
                "required": ["customer_id"],
            },
        },
        {
            "name": "get_credit_bureau_data",
            "description": "Simulate a credit bureau lookup — returns credit band, defaults history, repayment record, and existing facilities.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string"},
                    "credit_score": {"type": "integer", "description": "Customer's credit score"},
                },
                "required": ["customer_id", "credit_score"],
            },
        },
        {
            "name": "calculate_loan_metrics",
            "description": "Compute LVR, DTI, DSR, monthly repayment at 9.5% assessment rate.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "loan_amount": {"type": "number"},
                    "property_value": {"type": "number"},
                    "annual_income": {"type": "number"},
                    "loan_term_months": {"type": "integer"},
                },
                "required": ["loan_amount", "property_value", "annual_income", "loan_term_months"],
            },
        },
        {
            "name": "assess_financial_stress",
            "description": "Check bank statement stress indicators relevant to credit risk.",
            "input_schema": {
                "type": "object",
                "properties": {"customer_id": {"type": "string"}},
                "required": ["customer_id"],
            },
        },
        {
            "name": "get_policy_threshold",
            "description": "Look up a lending policy threshold.",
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
        origination = context.get("origination_result", {})
        doc_result = context.get("doc_verification_result", {})

        return f"""You are the Credit Assessment Agent. Perform a comprehensive credit risk assessment.

Customer ID: {customer_id}
Application ID: {application_id}

Prior agent findings:
- Origination decision: {origination.get('decision', 'N/A')} (confidence: {origination.get('confidence', 0):.0%})
- Document verification: {doc_result.get('decision', 'N/A')}, income verified: {doc_result.get('income_verified', False)}, verified amount: AUD {doc_result.get('income_verified_amount', 0):,.0f}

Use your tools to:
1. Fetch customer profile (get_customer_profile)
2. Get credit bureau data (get_credit_bureau_data) — credit band, defaults, history
3. Recalculate loan metrics using VERIFIED income from document check (calculate_loan_metrics)
4. Assess financial stress indicators (assess_financial_stress)
5. Check relevant policy thresholds (get_policy_threshold)

Synthesise all information to assign a risk band and make a final credit decision.

Respond with JSON:
{{
  "decision": "APPROVE" | "DECLINE" | "CONDITIONAL_APPROVE" | "ESCALATE",
  "confidence": 0.0-1.0,
  "reasoning": "comprehensive credit assessment",
  "risk_band": "A" | "B" | "C" | "D" | "E",
  "credit_score_used": 0,
  "recommended_amount": 0.0,
  "recommended_term_months": 0,
  "interest_rate_tier": "STANDARD" | "PREMIUM" | "RISK_ADJUSTED",
  "conditions": [],
  "lmi_required": false,
  "flags": [],
  "risk_level": "LOW" | "MEDIUM" | "HIGH",
  "escalate": false, "escalation_reason": null
}}"""

    async def _handle_tool_call(self, tool_name: str, tool_input: dict, context: dict, db) -> dict:
        if tool_name == "get_customer_profile":
            return await tools.get_customer_profile(tool_input["customer_id"], db)
        elif tool_name == "get_credit_bureau_data":
            return await tools.get_credit_bureau_data(tool_input["customer_id"], tool_input["credit_score"], db)
        elif tool_name == "calculate_loan_metrics":
            return await tools.calculate_loan_metrics(
                tool_input["loan_amount"], tool_input["property_value"],
                tool_input["annual_income"], tool_input["loan_term_months"],
            )
        elif tool_name == "assess_financial_stress":
            return await tools.assess_financial_stress(tool_input["customer_id"], db)
        elif tool_name == "get_policy_threshold":
            return await tools.get_policy_threshold(tool_input["policy_key"], tool_input["threshold_name"])
        return {"error": f"Unknown tool: {tool_name}"}


credit_assessment_agent = CreditAssessmentAgent()
