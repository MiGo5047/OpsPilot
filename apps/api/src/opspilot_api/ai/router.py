import time
import uuid
from functools import lru_cache
from typing import Annotated, Protocol

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from redis.asyncio import Redis

from opspilot_api.ai.client import ChatTurn, LLMClient, get_llm_client
from opspilot_api.ai.gateway import registry
from opspilot_api.audit.models import record
from opspilot_api.auth.deps import Principal, require
from opspilot_api.auth.permissions import Permission
from opspilot_api.core.config import get_settings
from opspilot_api.core.db import tenant_session

router = APIRouter(prefix="/ai", tags=["ai"])

AIUser = Annotated[Principal, Depends(require(Permission.AI_USE))]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)


class ChatResponse(BaseModel):
    answer: str
    proposal_ids: list[uuid.UUID]
    tool_calls: list[str]
    model: str


class ToolInfo(BaseModel):
    name: str
    permission: str
    mode: str
    available_to_you: bool


class Limiter(Protocol):
    async def hit(self, key: str, limit: int) -> bool: ...


class RedisLimiter:
    def __init__(self, redis: Redis) -> None:
        self._r = redis

    async def hit(self, key: str, limit: int) -> bool:
        k = f"ratelimit:{key}:{time.strftime('%Y%m%d')}"
        n = await self._r.incr(k)
        if n == 1:
            await self._r.expire(k, 60 * 60 * 25)
        return int(n) <= limit


class MemoryLimiter:
    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    async def hit(self, key: str, limit: int) -> bool:
        k = f"{key}:{time.strftime('%Y%m%d')}"
        self._counts[k] = self._counts.get(k, 0) + 1
        return self._counts[k] <= limit


@lru_cache
def get_limiter() -> Limiter:
    s = get_settings()
    if s.session_store == "memory":
        return MemoryLimiter()
    return RedisLimiter(Redis.from_url(s.redis_url, decode_responses=True))


@router.post("/chat", response_model=ChatResponse)
async def chat(
    principal: AIUser,
    body: ChatRequest,
    llm: Annotated[LLMClient, Depends(get_llm_client)],
    limiter: Annotated[Limiter, Depends(get_limiter)],
) -> ChatResponse:
    if not await limiter.hit(f"ai:{principal.tenant_id}", get_settings().ai_daily_request_limit):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Daily AI request limit reached")
    try:
        result = await llm.run_assistant(principal, body.message, body.history)
    except Exception as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "The AI provider failed; try again") from e
    async with tenant_session(principal.tenant_id) as db:
        await record(
            db,
            tenant_id=principal.tenant_id,
            actor_user_id=principal.user_id,
            actor_kind="ai",
            action="ai.chat",
            target_type="assistant",
            details={
                "model": result.model,
                "tool_calls": result.tool_calls,
                "proposals": [str(p) for p in result.proposal_ids],
                "message_chars": len(body.message),
            },
        )
    return ChatResponse(
        answer=result.answer,
        proposal_ids=result.proposal_ids,
        tool_calls=result.tool_calls,
        model=result.model,
    )


@router.get("/tools", response_model=list[ToolInfo])
async def list_tools(principal: AIUser) -> list[ToolInfo]:
    return [
        ToolInfo(
            name=s.name,
            permission=s.permission.value,
            mode=s.mode.value,
            available_to_you=principal.can(s.permission),
        )
        for s in registry().values()
    ]
