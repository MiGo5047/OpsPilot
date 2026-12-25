"""A deterministic, rule-based stand-in model for local dev, demos and tests.

It drives the SAME agent, tool gateway and structured output as a real LLM, so
the full permission and proposal path is exercised without an API key.
"""

import json
import re
from typing import Any

from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

_ADJUST = re.compile(
    r"\b(add|receive|remove|subtract|sold|sell)\s+(\d+)\s+(?:units?\s+)?(?:of\s+)?([A-Za-z0-9._-]+)",
    re.IGNORECASE,
)


def _last_user_text(messages: list[ModelMessage]) -> str:
    for msg in reversed(messages):
        if isinstance(msg, ModelRequest):
            for part in msg.parts:
                if isinstance(part, UserPromptPart) and isinstance(part.content, str):
                    return part.content
    return ""


def _tool_returns(messages: list[ModelMessage]) -> list[ToolReturnPart]:
    last = messages[-1]
    if isinstance(last, ModelRequest):
        return [p for p in last.parts if isinstance(p, ToolReturnPart)]
    return []


def _final(info: AgentInfo, answer: str) -> ModelResponse:
    if info.output_tools:
        tool = info.output_tools[0]
        return ModelResponse(parts=[ToolCallPart(tool.name, {"answer": answer})])
    return ModelResponse(parts=[TextPart(json.dumps({"answer": answer}))])


def _describe(ret: ToolReturnPart) -> str:
    content: Any = ret.content
    name = ret.tool_name
    if isinstance(content, dict) and "error" in content:
        return f"I couldn't do that: {content['error']}"
    if name == "low_stock_report":
        if not content:
            return "No products are at or below their reorder point."
        lines = [
            f"- {r['name']} ({r['sku']}): {r['on_hand']} on hand, reorder point "
            f"{r['reorder_point']}, suggest ordering {r['suggested_reorder']}"
            for r in content
        ]
        return f"{len(content)} product(s) need reordering:\n" + "\n".join(lines)
    if name == "inventory_summary":
        return (
            f"You stock {content['product_count']} products, {content['total_units']} units in "
            f"total, worth {content['stock_value']}. {content['low_stock_count']} are low on stock."
        )
    if name == "search_products":
        if not content:
            return "No matching products."
        return "\n".join(
            f"- {r['name']} ({r['sku']}): {r['on_hand']} {r['unit']} on hand" for r in content
        )
    if name == "propose_stock_adjustment":
        return (
            f"I've created a proposal: {content['summary']}. Stock has NOT changed; "
            "a manager needs to approve it on the Approvals page."
        )
    if name == "recent_movements":
        return "\n".join(f"- {m['at'][:10]}: {m['delta']:+d} ({m['reason']})" for m in content)
    return json.dumps(content, default=str)[:1000]


def offline_logic(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
    returns = _tool_returns(messages)
    if returns:
        return _final(info, "\n\n".join(_describe(r) for r in returns))

    text = _last_user_text(messages)
    available = {t.name for t in info.function_tools}
    lowered = text.lower()

    def call(name: str, args: dict[str, Any]) -> ModelResponse:
        if name not in available:
            return _final(info, f"Your role doesn't allow the '{name}' action.")
        return ModelResponse(parts=[ToolCallPart(name, args)])

    if m := _ADJUST.search(text):
        verb, qty, sku = m.group(1).lower(), int(m.group(2)), m.group(3)
        delta = qty if verb in ("add", "receive") else -qty
        reason = "receipt" if delta > 0 else ("sale" if verb in ("sold", "sell") else "adjustment")
        return call(
            "propose_stock_adjustment",
            {
                "sku": sku,
                "quantity_delta": delta,
                "reason": reason,
                "rationale": f"User asked: {text}",
            },
        )
    if any(w in lowered for w in ("low stock", "reorder", "running out", "low on")):
        return call("low_stock_report", {})
    if any(w in lowered for w in ("summary", "value", "overview", "how much stock", "total")):
        return call("inventory_summary", {})
    if m := re.search(r"(?:history|movements)\s+(?:for|of)\s+([A-Za-z0-9._-]+)", text, re.I):
        return call("recent_movements", {"sku": m.group(1)})
    if m := re.search(r"(?:find|search|look up|show)\s+(.+)", text, re.I):
        return call("search_products", {"query": m.group(1).strip(" ?.")})
    return _final(
        info,
        "I'm running in offline demo mode. Try: 'What is low on stock?', "
        "'Give me an inventory summary', 'Find cable', or 'Add 20 units of SKU-1001'.",
    )


def offline_model() -> FunctionModel:
    return FunctionModel(offline_logic, model_name="opspilot-offline")
