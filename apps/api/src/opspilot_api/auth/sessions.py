"""Server-side sessions. The browser only holds an opaque random session id."""

import json
import secrets
import time
import uuid
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Protocol

from redis.asyncio import Redis

from opspilot_api.core.config import get_settings


@dataclass(frozen=True, slots=True)
class SessionData:
    user_id: uuid.UUID
    tenant_id: uuid.UUID
    csrf_token: str
    created_at: float

    def to_json(self) -> str:
        d = asdict(self)
        d["user_id"] = str(self.user_id)
        d["tenant_id"] = str(self.tenant_id)
        return json.dumps(d)

    @classmethod
    def from_json(cls, raw: str) -> SessionData:
        d = json.loads(raw)
        return cls(
            user_id=uuid.UUID(d["user_id"]),
            tenant_id=uuid.UUID(d["tenant_id"]),
            csrf_token=d["csrf_token"],
            created_at=d["created_at"],
        )


class SessionStore(Protocol):
    async def create(self, user_id: uuid.UUID, tenant_id: uuid.UUID) -> tuple[str, SessionData]: ...
    async def get(self, session_id: str) -> SessionData | None: ...
    async def delete(self, session_id: str) -> None: ...
    async def put_login_state(self, state: str, data: dict[str, str], ttl: int) -> None: ...
    async def pop_login_state(self, state: str) -> dict[str, str] | None: ...


def _new(user_id: uuid.UUID, tenant_id: uuid.UUID) -> tuple[str, SessionData]:
    return secrets.token_urlsafe(32), SessionData(
        user_id=user_id,
        tenant_id=tenant_id,
        csrf_token=secrets.token_urlsafe(24),
        created_at=time.time(),
    )


class RedisSessionStore:
    def __init__(self, redis: Redis, ttl_seconds: int) -> None:
        self._redis = redis
        self._ttl = ttl_seconds

    @staticmethod
    def _key(session_id: str) -> str:
        return f"session:{session_id}"

    async def create(self, user_id: uuid.UUID, tenant_id: uuid.UUID) -> tuple[str, SessionData]:
        sid, data = _new(user_id, tenant_id)
        await self._redis.set(self._key(sid), data.to_json(), ex=self._ttl)
        return sid, data

    async def get(self, session_id: str) -> SessionData | None:
        raw = await self._redis.get(self._key(session_id))
        if not raw:
            return None
        return SessionData.from_json(raw if isinstance(raw, str) else raw.decode())

    async def delete(self, session_id: str) -> None:
        await self._redis.delete(self._key(session_id))

    async def put_login_state(self, state: str, data: dict[str, str], ttl: int) -> None:
        await self._redis.set(f"oidc_state:{state}", json.dumps(data), ex=ttl)

    async def pop_login_state(self, state: str) -> dict[str, str] | None:
        raw = await self._redis.getdel(f"oidc_state:{state}")
        return json.loads(raw) if raw else None


class MemorySessionStore:
    """For local dev and tests only; refused in staging/production by settings."""

    def __init__(self, ttl_seconds: int) -> None:
        self._ttl = ttl_seconds
        self._items: dict[str, SessionData] = {}
        self._states: dict[str, tuple[float, dict[str, str]]] = {}

    async def create(self, user_id: uuid.UUID, tenant_id: uuid.UUID) -> tuple[str, SessionData]:
        sid, data = _new(user_id, tenant_id)
        self._items[sid] = data
        return sid, data

    async def get(self, session_id: str) -> SessionData | None:
        data = self._items.get(session_id)
        if data and time.time() - data.created_at > self._ttl:
            self._items.pop(session_id, None)
            return None
        return data

    async def delete(self, session_id: str) -> None:
        self._items.pop(session_id, None)

    async def put_login_state(self, state: str, data: dict[str, str], ttl: int) -> None:
        self._states[state] = (time.time() + ttl, data)

    async def pop_login_state(self, state: str) -> dict[str, str] | None:
        item = self._states.pop(state, None)
        if item is None or item[0] < time.time():
            return None
        return item[1]


@lru_cache
def get_session_store() -> SessionStore:
    s = get_settings()
    if s.session_store == "memory":
        return MemorySessionStore(s.session_ttl_seconds)
    return RedisSessionStore(
        Redis.from_url(s.redis_url, decode_responses=True), s.session_ttl_seconds
    )
