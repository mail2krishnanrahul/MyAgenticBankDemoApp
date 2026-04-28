"""Document Verification Agent — Layer 2 Lending: Tool-based document validation."""
from typing import Any, Dict
from app.core.agent import BaseAgent
from app.core.tools import banking_tools as tools


class DocumentVerificationAgent(BaseAgent):
    name = "DocumentVerificationAgent"
    layer = "L2_LENDING"
    policy_key = "kyc_policy"
    description = "Verifies submitted documents: identity, income, and bank statements"

    tools = [
        {
            "name": "get_submitted_documents",
            "description": "Retrieve all documents submitted for the loan application.",
            "input_schema": {
                "type": "object",
                "properties": {"application_id": {"type": "string"}},
                "required": ["application_id"],
            },
        },
        {
            "name": "verify_document",
            "description": "Validate a document's authenticity, check for expiry, tampering, photo match, and extract any stress flags.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "doc_type": {"type": "string"},
                    "doc_content": {"type": "object"},
                },
                "required": ["doc_type", "doc_content"],
            },
        },
        {
            "name": "check_income_consistency",
            "description": "Cross-check stated income against documented income from payslips or tax returns.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "stated_income": {"type": "number", "description": "Income declared by customer"},
                    "doc_income": {"type": "number", "description": "Income shown in documents"},
                    "employment_status": {"type": "string", "description": "EMPLOYED_FULL_TIME, SELF_EMPLOYED, etc."},
                },
                "required": ["stated_income", "doc_income", "employment_status"],
            },
        },
        {
            "name": "assess_financial_stress",
            "description": "Analyse bank statement stress indicators: overdrafts, dishonours, gambling.",
            "input_schema": {
                "type": "object",
                "properties": {"customer_id": {"type": "string"}},
                "required": ["customer_id"],
            },
        },
        {
            "name": "get_customer_profile",
            "description": "Fetch customer profile to cross-reference against document details.",
            "input_schema": {
                "type": "object",
                "properties": {"customer_id": {"type": "string"}},
                "required": ["customer_id"],
            },
        },
    ]

    def _build_task_message(self, context: Dict[str, Any]) -> str:
        customer_id = context.get("customer_id") or context.get("customer", {}).get("id")
        application_id = context.get("application_id") or context.get("loan", {}).get("application_id")
        return f"""You are the Document Verification Agent. Verify all documents for this loan application.

Customer ID: {customer_id}
Application ID: {application_id}

Use your tools to:
1. Retrieve all submitted documents (get_submitted_documents)
2. Verify each document individually (verify_document) — check expiry, tamper, photo match
3. Cross-check stated income vs documented income (check_income_consistency)
4. Assess financial stress from bank statements (assess_financial_stress)
5. Fetch customer profile to verify name/DOB consistency (get_customer_profile)

Respond with JSON:
{{
  "decision": "VERIFIED" | "UNVERIFIED" | "ESCALATE",
  "confidence": 0.0-1.0,
  "reasoning": "document-by-document assessment",
  "documents_verified": [{{"doc_type": "...", "status": "PASS|FAIL|FLAG", "confidence": 0.0, "notes": "..."}}],
  "income_verified": true/false,
  "income_verified_amount": 0.0,
  "income_discrepancy": false,
  "financial_stress_indicators": [],
  "flags": [],
  "risk_level": "LOW" | "MEDIUM" | "HIGH",
  "escalate": true/false, "escalation_reason": null
}}"""

    async def _handle_tool_call(self, tool_name: str, tool_input: dict, context: dict, db) -> dict:
        if tool_name == "get_submitted_documents":
            return await tools.get_submitted_documents(tool_input["application_id"], db)
        elif tool_name == "verify_document":
            return await tools.verify_document(tool_input["doc_type"], tool_input.get("doc_content", {}))
        elif tool_name == "check_income_consistency":
            return await tools.check_income_consistency(
                tool_input["stated_income"], tool_input["doc_income"], tool_input["employment_status"]
            )
        elif tool_name == "assess_financial_stress":
            return await tools.assess_financial_stress(tool_input["customer_id"], db)
        elif tool_name == "get_customer_profile":
            return await tools.get_customer_profile(tool_input["customer_id"], db)
        return {"error": f"Unknown tool: {tool_name}"}


document_verification_agent = DocumentVerificationAgent()
