"""KYC Agent — Layer 2 Compliance: Identity verification using tool-based investigation."""
from typing import Any, Dict
from app.core.agent import BaseAgent
from app.core.tools import banking_tools as tools


class KYCAgent(BaseAgent):
    name = "KYCAgent"
    layer = "L2_COMPLIANCE"
    policy_key = "kyc_policy"
    description = "Verifies customer identity and assigns KYC risk classification"

    tools = [
        {
            "name": "get_customer_profile",
            "description": "Fetch the full customer profile from the registry including identity details, PEP flags, and employment.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Customer ID to look up"}
                },
                "required": ["customer_id"],
            },
        },
        {
            "name": "get_submitted_documents",
            "description": "Retrieve all documents submitted by the customer for this application (passport, payslips, bank statements).",
            "input_schema": {
                "type": "object",
                "properties": {
                    "application_id": {"type": "string", "description": "Loan application ID"}
                },
                "required": ["application_id"],
            },
        },
        {
            "name": "verify_document",
            "description": "Validate a specific document — checks expiry, tamper detection, MRZ verification, photo match confidence.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "doc_type": {"type": "string", "description": "Document type (PASSPORT, DRIVERS_LICENCE, PAYSLIP, BANK_STATEMENT)"},
                    "doc_content": {"type": "object", "description": "Document content/metadata to verify"},
                },
                "required": ["doc_type", "doc_content"],
            },
        },
        {
            "name": "search_adverse_media",
            "description": "Search for adverse media, PEP status, and negative news associations for the customer.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "full_name": {"type": "string", "description": "Customer full name"},
                    "nationality": {"type": "string", "description": "Customer nationality"},
                },
                "required": ["full_name", "nationality"],
            },
        },
        {
            "name": "check_jurisdiction_risk",
            "description": "Check the risk classification of a country/jurisdiction for KYC due diligence purposes.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "country": {"type": "string", "description": "Country or nationality to assess"}
                },
                "required": ["country"],
            },
        },
    ]

    def _build_task_message(self, context: Dict[str, Any]) -> str:
        customer_id = context.get("customer_id") or context.get("customer", {}).get("id")
        application_id = context.get("application_id") or context.get("loan", {}).get("application_id")
        existing_flags = context.get("existing_flags", [])

        return f"""You are the KYC Compliance Agent. Perform a full Know Your Customer assessment.

Customer ID: {customer_id}
Application ID: {application_id or 'N/A (standalone KYC)'}
Pre-existing flags from prior agents: {existing_flags}

Use your tools to:
1. Fetch the customer profile (get_customer_profile)
2. Retrieve and verify submitted identity documents (get_submitted_documents, verify_document)
3. Search for adverse media and PEP status (search_adverse_media)
4. Check jurisdiction risk for the customer's nationality (check_jurisdiction_risk)
5. Determine Standard Due Diligence (SDD) vs Enhanced Due Diligence (EDD)

After your investigation, respond with a JSON decision:
{{
  "decision": "PASS" | "FAIL" | "ESCALATE",
  "confidence": 0.0-1.0,
  "reasoning": "detailed explanation referencing your tool findings",
  "risk_level": "LOW" | "MEDIUM" | "HIGH",
  "due_diligence_type": "SDD" | "EDD",
  "identity_verified": true/false,
  "flags": ["list of specific concerns found"],
  "escalate": true/false,
  "escalation_reason": "reason or null"
}}"""

    async def _handle_tool_call(self, tool_name: str, tool_input: dict, context: dict, db) -> dict:
        if tool_name == "get_customer_profile":
            return await tools.get_customer_profile(tool_input["customer_id"], db)
        elif tool_name == "get_submitted_documents":
            return await tools.get_submitted_documents(tool_input["application_id"], db)
        elif tool_name == "verify_document":
            return await tools.verify_document(tool_input["doc_type"], tool_input.get("doc_content", {}))
        elif tool_name == "search_adverse_media":
            return await tools.search_adverse_media(tool_input["full_name"], tool_input.get("nationality", ""))
        elif tool_name == "check_jurisdiction_risk":
            return await tools.check_jurisdiction_risk(tool_input["country"])
        return {"error": f"Unknown tool: {tool_name}"}


kyc_agent = KYCAgent()
