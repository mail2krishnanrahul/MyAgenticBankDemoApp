"""BaseAgent: Stateless, policy-aware, decision-trace emitting agent framework.

Two invocation paths:
  - Simple (no tools): receives pre-built context dict, calls LLM once
  - Tool-use (tools defined): receives brief task message, calls tools to gather data,
    then produces final JSON decision
"""
import uuid
import time
from datetime import datetime
from typing import Any, Dict, List, Optional
from app.core import llm_client, policy_engine
from app.core.event_bus import event_bus, AgentEvent


class AgentResult:
    def __init__(
        self,
        decision: str,
        confidence: float,
        reasoning: str,
        output: dict,
        escalated: bool = False,
        escalation_reason: Optional[str] = None,
        trace_id: Optional[str] = None,
        duration_ms: int = 0,
        tokens_used: int = 0,
        tool_calls: Optional[List[dict]] = None,
    ):
        self.decision = decision
        self.confidence = confidence
        self.reasoning = reasoning
        self.output = output
        self.escalated = escalated
        self.escalation_reason = escalation_reason
        self.trace_id = trace_id
        self.duration_ms = duration_ms
        self.tokens_used = tokens_used
        self.tool_calls = tool_calls or []


class BaseAgent:
    """
    Stateless agent base class.

    With tools defined: agent receives a brief task message and uses Anthropic
    tool_use to actively fetch the data it needs before rendering a decision.

    Without tools: agent receives a pre-built context dict (legacy simple path).
    """
    name: str = "BaseAgent"
    layer: str = "L2_DOMAIN"
    policy_key: str = "base_policy"
    description: str = ""
    tools: List[dict] = []  # Anthropic tool definitions — empty = simple path

    async def invoke(
        self,
        context: Dict[str, Any],
        workflow_run_id: Optional[str] = None,
        workflow_step_id: Optional[str] = None,
        db=None,
    ) -> AgentResult:
        trace_id = str(uuid.uuid4())

        await event_bus.publish(AgentEvent(
            event_type="agent.started",
            workflow_run_id=workflow_run_id or "standalone",
            agent_name=self.name,
            agent_layer=self.layer,
            data={
                "trace_id": trace_id,
                "description": self.description,
                "tool_count": len(self.tools),
            },
        ))

        try:
            import anthropic as _anthropic
            if self.tools and db is not None:
                result = await self._invoke_with_tools(context, trace_id, workflow_run_id, workflow_step_id, db)
            else:
                result = await self._invoke_simple(context, trace_id, workflow_run_id, workflow_step_id, db)

            await event_bus.publish(AgentEvent(
                event_type="agent.escalated" if result.escalated else "agent.completed",
                workflow_run_id=workflow_run_id or "standalone",
                agent_name=self.name,
                agent_layer=self.layer,
                data={
                    "trace_id": trace_id,
                    "decision": result.decision,
                    "confidence": result.confidence,
                    "escalated": result.escalated,
                    "duration_ms": result.duration_ms,
                    "tool_calls": len(result.tool_calls),
                    "flags": result.output.get("flags", []),
                },
            ))

            return result

        except _anthropic.AuthenticationError:
            raise  # Re-raise auth errors immediately — don't swallow them
        except Exception as e:
            await event_bus.publish(AgentEvent(
                event_type="agent.failed",
                workflow_run_id=workflow_run_id or "standalone",
                agent_name=self.name,
                agent_layer=self.layer,
                data={"error": str(e), "trace_id": trace_id},
            ))
            raise

    # ─── Simple path (no tools) ───────────────────────────────────────────────

    async def _invoke_simple(self, context, trace_id, workflow_run_id, workflow_step_id, db):
        system_prompt = policy_engine.get_system_prompt(self.policy_key)
        user_message = self._build_user_message(context)
        llm_response = await llm_client.complete_structured(system_prompt, user_message)
        return self._build_result(llm_response, trace_id, context, workflow_run_id, workflow_step_id, db)

    def _build_user_message(self, context: Dict[str, Any]) -> str:
        """Format context dict as user message. Override in subclasses."""
        import json
        return (
            f"Please analyse the following case and provide your assessment as JSON.\n\n"
            f"```json\n{json.dumps(context, indent=2, default=str)}\n```"
        )

    # ─── Tool-use path ────────────────────────────────────────────────────────

    async def _invoke_with_tools(self, context, trace_id, workflow_run_id, workflow_step_id, db):
        system_prompt = policy_engine.get_system_prompt(self.policy_key)
        task_message = self._build_task_message(context)

        async def tool_handler(tool_name: str, tool_input: dict) -> dict:
            return await self._handle_tool_call(tool_name, tool_input, context, db)

        llm_response = await llm_client.complete_with_tools(
            system_prompt=system_prompt,
            task_message=task_message,
            tools=self.tools,
            tool_handler=tool_handler,
        )
        return await self._build_result_async(llm_response, trace_id, context, workflow_run_id, workflow_step_id, db)

    def _build_task_message(self, context: Dict[str, Any]) -> str:
        """
        Build a brief task briefing for tool-use mode.
        Override in subclasses to provide agent-specific task framing.
        """
        return (
            f"You are the {self.name}. Use your available tools to gather the information "
            f"you need, then render a decision as JSON.\n\n"
            f"Context IDs: {context}"
        )

    async def _handle_tool_call(self, tool_name: str, tool_input: dict, context: dict, db) -> dict:
        """
        Handle a tool call from the LLM.
        Override in subclasses to implement agent-specific tool routing.
        """
        return {"error": f"Tool {tool_name} not implemented for {self.name}"}

    # ─── Shared result building ───────────────────────────────────────────────

    def _build_result(self, llm_response, trace_id, context, workflow_run_id, workflow_step_id, db):
        """Sync version — schedules trace recording as a side effect."""
        import asyncio
        parsed = llm_response["parsed"]
        decision = str(parsed.get("decision", "ESCALATE")).upper()
        confidence = float(parsed.get("confidence", 0.5))
        reasoning = str(parsed.get("reasoning", ""))
        escalated = bool(parsed.get("escalate", False)) or decision == "ESCALATE"
        escalation_reason = parsed.get("escalation_reason")
        tool_calls = llm_response.get("tool_calls", [])

        result = AgentResult(
            decision=decision,
            confidence=confidence,
            reasoning=reasoning,
            output=parsed,
            escalated=escalated,
            escalation_reason=escalation_reason,
            trace_id=trace_id,
            duration_ms=llm_response["duration_ms"],
            tokens_used=llm_response["tokens_used"],
            tool_calls=tool_calls,
        )

        if db is not None:
            asyncio.ensure_future(self._record_trace(trace_id, context, result, workflow_run_id, workflow_step_id, db))

        return result

    async def _build_result_async(self, llm_response, trace_id, context, workflow_run_id, workflow_step_id, db):
        """Async version — awaits trace recording directly."""
        parsed = llm_response["parsed"]
        decision = str(parsed.get("decision", "ESCALATE")).upper()
        confidence = float(parsed.get("confidence", 0.5))
        reasoning = str(parsed.get("reasoning", ""))
        escalated = bool(parsed.get("escalate", False)) or decision == "ESCALATE"
        escalation_reason = parsed.get("escalation_reason")
        tool_calls = llm_response.get("tool_calls", [])

        result = AgentResult(
            decision=decision,
            confidence=confidence,
            reasoning=reasoning,
            output=parsed,
            escalated=escalated,
            escalation_reason=escalation_reason,
            trace_id=trace_id,
            duration_ms=llm_response["duration_ms"],
            tokens_used=llm_response["tokens_used"],
            tool_calls=tool_calls,
        )

        if db is not None:
            await self._record_trace(trace_id, context, result, workflow_run_id, workflow_step_id, db)

        return result

    async def _record_trace(
        self,
        trace_id: str,
        context: dict,
        result: AgentResult,
        workflow_run_id: Optional[str],
        workflow_step_id: Optional[str],
        db,
    ):
        from app.models.decision_trace import DecisionTrace
        policy_version_id = policy_engine.get_cached_version_id(self.policy_key)

        trace = DecisionTrace(
            id=trace_id,
            workflow_run_id=workflow_run_id,
            workflow_step_id=workflow_step_id,
            agent_name=self.name,
            agent_layer=self.layer,
            policy_key=self.policy_key,
            policy_version_id=policy_version_id,
            inputs=context,
            reasoning=result.reasoning,
            confidence=result.confidence,
            decision=result.decision,
            output=result.output,
            escalated=result.escalated,
            escalation_reason=result.escalation_reason,
            llm_tokens_used=result.tokens_used,
            duration_ms=result.duration_ms,
            tool_calls=result.tool_calls,
        )
        db.add(trace)
        await db.flush()
