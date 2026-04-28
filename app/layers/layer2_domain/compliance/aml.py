"""AML Agent — Layer 2 Compliance: Tool-based transaction pattern analysis."""
from typing import Any, Dict
from app.core.agent import BaseAgent
from app.core.tools import banking_tools as tools


class AMLAgent(BaseAgent):
    name = "AMLAgent"
    layer = "L2_COMPLIANCE"
    policy_key = "aml_policy"
    description = "Analyses transaction patterns for money laundering indicators"

    tools = [
        {
            "name": "get_customer_profile",
            "description": "Fetch customer profile including PEP flag, risk profile, AML risk score, and employment.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Customer ID"}
                },
                "required": ["customer_id"],
            },
        },
        {
            "name": "get_transaction_profile",
            "description": "Fetch full transaction profile with derived metrics: cash intensity, savings rate, international activity.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Customer ID"}
                },
                "required": ["customer_id"],
            },
        },
        {
            "name": "analyze_transaction_patterns",
            "description": "Run automated AML pattern detection: structuring, income-spend mismatch, property flipping, PEP complex structure.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Customer ID to analyze"}
                },
                "required": ["customer_id"],
            },
        },
        {
            "name": "assess_financial_stress",
            "description": "Check for financial stress indicators: overdrawn days, dishonours, gambling patterns.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Customer ID"}
                },
                "required": ["customer_id"],
            },
        },
        {
            "name": "get_policy_threshold",
            "description": "Look up a specific AML policy threshold (e.g., cash transaction reporting threshold, velocity limits).",
            "input_schema": {
                "type": "object",
                "properties": {
                    "policy_key": {"type": "string", "description": "Policy key (e.g. aml_policy)"},
                    "threshold_name": {"type": "string", "description": "Threshold name to look up"},
                },
                "required": ["policy_key", "threshold_name"],
            },
        },
    ]

    def _build_task_message(self, context: Dict[str, Any]) -> str:
        customer_id = context.get("customer_id") or context.get("customer", {}).get("id")
        loan = context.get("loan", {})
        loan_amount = loan.get("loan_amount", 0)
        purpose = loan.get("purpose", "N/A")

        return f"""You are the AML Monitoring Agent. Conduct a thorough anti-money laundering analysis.

Customer ID: {customer_id}
Loan Amount: AUD {loan_amount:,.0f}
Loan Purpose: {purpose}

Use your tools to:
1. Fetch the customer profile (get_customer_profile) — check PEP flag, existing AML score
2. Fetch and analyse transaction profile (get_transaction_profile, analyze_transaction_patterns)
3. Check for financial stress indicators (assess_financial_stress)
4. Look up relevant AML thresholds as needed (get_policy_threshold)

Apply the following ML typology analysis:
- Structuring: unusual cash transaction patterns near reporting thresholds
- Income-spend mismatch: spending inconsistent with stated income
- Loan-back: deposit patterns followed immediately by loan applications
- Property flipping: rapid property transaction sequences
- PEP + complex structure: elevated risk for politically exposed persons with complex vehicles

After your investigation, respond with JSON:
{{
  "decision": "PASS" | "ESCALATE" | "DECLINE",
  "confidence": 0.0-1.0,
  "reasoning": "detailed AML analysis referencing tool findings",
  "risk_score": 0.0-1.0,
  "risk_level": "LOW" | "MEDIUM" | "HIGH",
  "typologies_detected": ["list of ML typologies identified"],
  "flags": ["specific concerns"],
  "sar_required": true/false,
  "sar_reason": "reason or null",
  "escalate": true/false,
  "escalation_reason": "reason or null"
}}"""

    async def _handle_tool_call(self, tool_name: str, tool_input: dict, context: dict, db) -> dict:
        if tool_name == "get_customer_profile":
            return await tools.get_customer_profile(tool_input["customer_id"], db)
        elif tool_name == "get_transaction_profile":
            return await tools.get_transaction_profile(tool_input["customer_id"], db)
        elif tool_name == "analyze_transaction_patterns":
            return await tools.analyze_transaction_patterns(tool_input["customer_id"], db)
        elif tool_name == "assess_financial_stress":
            return await tools.assess_financial_stress(tool_input["customer_id"], db)
        elif tool_name == "get_policy_threshold":
            return await tools.get_policy_threshold(tool_input["policy_key"], tool_input["threshold_name"])
        return {"error": f"Unknown tool: {tool_name}"}


aml_agent = AMLAgent()
