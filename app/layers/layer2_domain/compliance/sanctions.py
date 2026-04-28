"""Sanctions Screening Agent — Layer 2 Compliance: Tool-based OFAC/UN/DFAT screening."""
from typing import Any, Dict
from app.core.agent import BaseAgent
from app.core.tools import banking_tools as tools


class SanctionsAgent(BaseAgent):
    name = "SanctionsAgent"
    layer = "L2_COMPLIANCE"
    policy_key = "sanctions_policy"
    description = "Screens customer against OFAC, UN, and DFAT sanctions lists"

    tools = [
        {
            "name": "get_customer_profile",
            "description": "Fetch the customer's full profile including name, DOB, nationality, employer, and address for screening.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "customer_id": {"type": "string", "description": "Customer ID"}
                },
                "required": ["customer_id"],
            },
        },
        {
            "name": "search_sanctions_list",
            "description": "Search consolidated sanctions lists (OFAC SDN, UN Consolidated, DFAT Australia) for a name match using fuzzy matching.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "full_name": {"type": "string", "description": "Full name to search"},
                    "dob": {"type": "string", "description": "Date of birth (YYYY-MM-DD) for confirmation"},
                    "nationality": {"type": "string", "description": "Nationality for context"},
                },
                "required": ["full_name"],
            },
        },
        {
            "name": "check_jurisdiction_risk",
            "description": "Check if a country is subject to comprehensive sanctions or requires enhanced due diligence.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "country": {"type": "string", "description": "Country name to check"}
                },
                "required": ["country"],
            },
        },
        {
            "name": "search_adverse_media",
            "description": "Check for adverse media, PEP associations, and known sanctions-related news.",
            "input_schema": {
                "type": "object",
                "properties": {
                    "full_name": {"type": "string", "description": "Full name to search"},
                    "nationality": {"type": "string", "description": "Nationality for context"},
                },
                "required": ["full_name", "nationality"],
            },
        },
    ]

    def _build_task_message(self, context: Dict[str, Any]) -> str:
        customer_id = context.get("customer_id") or context.get("customer", {}).get("id")
        return f"""You are the Sanctions Screening Agent. Conduct a thorough sanctions screening.

Customer ID: {customer_id}

Use your tools to:
1. Fetch the customer profile (get_customer_profile) — get name, DOB, nationality
2. Search all sanctions lists for the customer's name (search_sanctions_list) — apply fuzzy matching
3. If employer or related entities exist, also screen them
4. Check if the customer's nationality is a high-risk or sanctioned jurisdiction (check_jurisdiction_risk)
5. Check adverse media for sanctions-related associations (search_adverse_media)

Important: If a name match is found, cross-check DOB and nationality before confirming.
A surname match alone is NOT sufficient for a positive match.

After your investigation, respond with JSON:
{{
  "decision": "CLEAR" | "MATCH" | "POTENTIAL_MATCH" | "ESCALATE",
  "confidence": 0.0-1.0,
  "reasoning": "detailed screening rationale",
  "matches_found": [],
  "potential_matches": [],
  "high_risk_jurisdiction": true/false,
  "flags": [],
  "risk_level": "LOW" | "MEDIUM" | "HIGH",
  "escalate": true/false,
  "escalation_reason": "reason or null"
}}"""

    async def _handle_tool_call(self, tool_name: str, tool_input: dict, context: dict, db) -> dict:
        if tool_name == "get_customer_profile":
            return await tools.get_customer_profile(tool_input["customer_id"], db)
        elif tool_name == "search_sanctions_list":
            return await tools.search_sanctions_list(
                tool_input["full_name"],
                tool_input.get("dob"),
                tool_input.get("nationality"),
            )
        elif tool_name == "check_jurisdiction_risk":
            return await tools.check_jurisdiction_risk(tool_input["country"])
        elif tool_name == "search_adverse_media":
            return await tools.search_adverse_media(tool_input["full_name"], tool_input.get("nationality", ""))
        return {"error": f"Unknown tool: {tool_name}"}


sanctions_agent = SanctionsAgent()
