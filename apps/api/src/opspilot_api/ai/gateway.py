"""Tool permission gateway.

Rules enforced here, whatever the model asks for:
* Only tools registered in this module exist. There is no SQL tool.
* Every tool declares a permission; the caller's role is checked on each call.
* The tenant comes from the signed-in session (ToolContext), never from model output.
* Tools are READ or PROPOSE. A PROPOSE tool only creates a pending proposal; the
  actual change runs later, after a person approves it.
* Every call is audited, and results are size-capped before reaching the model.
"""

import enum
import functools
import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Concatenate

from pydantic_ai import RunContext, Tool

from opspilot_api.audit.models import record
from opspilot_api.auth.deps import Principal
from opspilot_api.auth.permissions import Permission
from opspilot_api.core.db import tenant_session

MAX_RESULT_CHARS = 8_000


class ToolMode(enum.StrEnum):
    READ = "read"
    PROPOSE = "propose"


@dataclass
class ToolContext:
    principal: Principal
    created_proposal_ids: list[uuid.UUID] = field(default_factory=list)
    tool_calls: list[str] = field(default_factory=list)


class ToolDenied(Exception):
    pass


@dataclass(frozen=True)
class ToolSpec:
    name: str
    permission: Permission
    mode: ToolMode
    tool: Tool[ToolContext]


_REGISTRY: dict[str, ToolSpec] = {}

type ToolFunc = Callable[Concatenate[RunContext[ToolContext], ...], Awaitable[Any]]


def gateway_tool(permission: Permission, mode: ToolMode) -> Callable[[ToolFunc], ToolFunc]:
    def decorator(func: ToolFunc) -> ToolFunc:
        name = func.__name__

        @functools.wraps(func)
        async def wrapper(ctx: RunContext[ToolContext], *args: Any, **kwargs: Any) -> Any:
            principal = ctx.deps.principal
            ctx.deps.tool_calls.append(name)
            allowed = principal.can(permission) and principal.can(Permission.AI_USE)
            async with tenant_session(principal.tenant_id) as db:
                await record(
                    db,
                    tenant_id=principal.tenant_id,
                    actor_user_id=principal.user_id,
                    actor_kind="ai",
                    action="ai.tool_called" if allowed else "ai.tool_denied",
                    target_type="tool",
                    target_id=name,
                    details={"args": _safe_args(kwargs), "mode": mode.value},
                )
            if not allowed:
                return {"error": f"Permission denied: {name} requires {permission.value}"}
            result = await func(ctx, *args, **kwargs)
            return _cap(result)

        spec = ToolSpec(
            name=name, permission=permission, mode=mode, tool=Tool(wrapper, takes_ctx=True)
        )
        if name in _REGISTRY:
            raise RuntimeError(f"Duplicate tool {name}")
        _REGISTRY[name] = spec
        return wrapper

    return decorator


def tools_for(principal: Principal) -> list[Tool[ToolContext]]:
    """Only offer the model the tools this user may use at all."""
    if not principal.can(Permission.AI_USE):
        return []
    return [s.tool for s in _REGISTRY.values() if principal.can(s.permission)]


def registry() -> dict[str, ToolSpec]:
    return dict(_REGISTRY)


def _safe_args(kwargs: dict[str, Any]) -> dict[str, Any]:
    return {k: (str(v)[:200]) for k, v in kwargs.items()}


def _cap(result: Any) -> Any:
    text = json.dumps(result, default=str)
    if len(text) <= MAX_RESULT_CHARS:
        return result
    return {"truncated": True, "data": text[:MAX_RESULT_CHARS]}
