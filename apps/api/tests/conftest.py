"""Test setup: a real PostgreSQL test database (RLS must be exercised for real)."""

import os
import tempfile
from collections.abc import AsyncIterator
from typing import Any

import pytest

_TEST_DB = os.getenv("OPSPILOT_TEST_DB", "opspilot_test")
_HOST = os.getenv("OPSPILOT_TEST_DB_HOST", "localhost")
os.environ.update(
    {
        "OPSPILOT_ENVIRONMENT": "test",
        "OPSPILOT_DATABASE_URL": f"postgresql+psycopg://opspilot_app:opspilot_app@{_HOST}:5432/{_TEST_DB}",
        "OPSPILOT_MIGRATION_DATABASE_URL": f"postgresql+psycopg://opspilot:opspilot@{_HOST}:5432/{_TEST_DB}",
        "OPSPILOT_SESSION_STORE": "memory",
        "OPSPILOT_DEV_LOGIN_ENABLED": "true",
        "OPSPILOT_COOKIE_SECURE": "false",
        "OPSPILOT_CELERY_EAGER": "true",
        "OPSPILOT_LLM_MODEL": "offline",
        "OPSPILOT_STORAGE_BACKEND": "local",
        "OPSPILOT_LOCAL_STORAGE_PATH": tempfile.mkdtemp(prefix="opspilot-test-"),
    }
)

import httpx  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

from opspilot_api.core import aio  # noqa: E402


def pytest_asyncio_loop_factories(config: Any, item: Any) -> dict[str, Any]:
    # psycopg async requires a selector event loop (Windows defaults to Proactor).
    return {"selector": aio.loop_factory}


def _migrate() -> None:
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option(
        "script_location", os.path.join(os.path.dirname(__file__), "..", "migrations")
    )
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session", autouse=True)
async def database() -> AsyncIterator[None]:
    _migrate()
    from opspilot_api.seed import seed

    await seed()
    yield
    from opspilot_api.core.db import get_engine

    await get_engine().dispose()


@pytest.fixture(scope="session")
def app() -> Any:
    from opspilot_api.main import app as fastapi_app

    return fastapi_app


class Client:
    """An authenticated test client that sends the CSRF header like the frontend does."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http
        self.csrf = ""

    async def login(self, email: str) -> dict[str, Any]:
        r = await self.http.post("/auth/dev-login", json={"email": email})
        assert r.status_code == 204, r.text
        me = (await self.http.get("/auth/me")).json()
        self.csrf = me["csrf_token"]
        return me

    async def get(self, url: str, **kw: Any) -> httpx.Response:
        return await self.http.get(url, **kw)

    async def post(self, url: str, **kw: Any) -> httpx.Response:
        headers = {"x-csrf-token": self.csrf, **kw.pop("headers", {})}
        return await self.http.post(url, headers=headers, **kw)


@pytest.fixture
async def client_factory(app: Any) -> AsyncIterator[Any]:
    opened: list[httpx.AsyncClient] = []

    async def make(email: str | None = None) -> Client:
        http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        opened.append(http)
        c = Client(http)
        if email:
            await c.login(email)
        return c

    yield make
    for h in opened:
        await h.aclose()
