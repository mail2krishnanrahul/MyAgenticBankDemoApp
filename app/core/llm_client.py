"""Anthropic Claude client wrapper — structured JSON output + tool use agentic loop."""
import json
import re
import time
from typing import Any, Callable, Dict, List, Optional
import anthropic
from app.config import settings

_client: Optional[anthropic.AsyncAnthropic] = None
MAX_TOOL_ITERATIONS = 10


def get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    return _client


def _extract_json(raw_text: str) -> dict:
    """Extract and parse JSON from an LLM text response."""
    text = raw_text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else text[3:]
        if text.endswith("```"):
            text = text.rsplit("```", 1)[0]
    text = text.strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass
        return {
            "decision": "ESCALATE",
            "confidence": 0.0,
            "reasoning": f"Agent returned unparseable response: {text[:200]}",
            "flags": ["PARSE_ERROR"],
            "risk_level": "HIGH",
            "escalate": True,
            "escalation_reason": "Agent output could not be parsed",
        }


async def complete_structured(
    system_prompt: str,
    user_message: str,
    model: str = "claude-opus-4-6",
    max_tokens: int = 2048,
) -> Dict[str, Any]:
    """Simple structured call — no tools. Returns parsed JSON + metadata."""
    client = get_client()
    start = time.monotonic()

    response = await client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=[{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user_message}],
    )

    duration_ms = int((time.monotonic() - start) * 1000)
    raw_text = response.content[0].text.strip()
    parsed = _extract_json(raw_text)
    tokens_used = response.usage.input_tokens + response.usage.output_tokens

    return {
        "parsed": parsed,
        "raw_text": raw_text,
        "tokens_used": tokens_used,
        "duration_ms": duration_ms,
        "model": model,
        "tool_calls": [],
    }


async def complete_with_tools(
    system_prompt: str,
    task_message: str,
    tools: List[dict],
    tool_handler: Callable,
    model: str = "claude-opus-4-6",
    max_tokens: int = 4096,
) -> Dict[str, Any]:
    """
    Agentic tool-use loop.

    The agent calls tools to gather data it needs, then produces a final JSON decision.
    Loop continues until stop_reason == 'end_turn' or MAX_TOOL_ITERATIONS is reached.

    Args:
        system_prompt: Policy-compiled system prompt (cached)
        task_message: Brief task description with key IDs
        tools: List of Anthropic tool definitions
        tool_handler: async callable(tool_name, tool_input) -> dict
        model: Claude model to use
        max_tokens: Max tokens per turn
    """
    client = get_client()
    start = time.monotonic()
    messages = [{"role": "user", "content": task_message}]
    tool_calls_log = []
    total_tokens = 0
    iterations = 0

    while iterations < MAX_TOOL_ITERATIONS:
        iterations += 1

        response = await client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=[{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}],
            tools=tools,
            messages=messages,
        )
        total_tokens += response.usage.input_tokens + response.usage.output_tokens

        if response.stop_reason == "end_turn":
            # Find final text block with JSON decision
            final_text = ""
            for block in response.content:
                if hasattr(block, "text"):
                    final_text = block.text
                    break
            parsed = _extract_json(final_text)
            duration_ms = int((time.monotonic() - start) * 1000)
            return {
                "parsed": parsed,
                "raw_text": final_text,
                "tokens_used": total_tokens,
                "duration_ms": duration_ms,
                "model": model,
                "tool_calls": tool_calls_log,
                "iterations": iterations,
            }

        if response.stop_reason == "tool_use":
            # Process all tool calls in this turn
            tool_results = []
            for block in response.content:
                if block.type == "tool_use":
                    tool_name = block.name
                    tool_input = block.input or {}

                    try:
                        result = await tool_handler(tool_name, tool_input)
                    except Exception as e:
                        result = {"error": f"Tool {tool_name} failed: {str(e)}"}

                    tool_calls_log.append({
                        "tool": tool_name,
                        "input": tool_input,
                        "result": result,
                        "iteration": iterations,
                    })

                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result, default=str),
                    })

            # Append assistant turn + tool results
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})
            continue

        # Unexpected stop reason — break and use whatever text we have
        break

    # Fallback if max iterations hit
    duration_ms = int((time.monotonic() - start) * 1000)
    return {
        "parsed": {
            "decision": "ESCALATE",
            "confidence": 0.3,
            "reasoning": f"Agent reached max tool iterations ({MAX_TOOL_ITERATIONS}). Manual review required.",
            "flags": ["MAX_ITERATIONS_REACHED"],
            "risk_level": "HIGH",
            "escalate": True,
            "escalation_reason": "Tool use loop did not converge",
        },
        "raw_text": "",
        "tokens_used": total_tokens,
        "duration_ms": duration_ms,
        "model": model,
        "tool_calls": tool_calls_log,
        "iterations": iterations,
    }
