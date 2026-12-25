"""Run async code from sync contexts (Celery tasks, CLI scripts)."""

import asyncio
import sys
from collections.abc import Coroutine
from typing import Any


def loop_factory() -> asyncio.AbstractEventLoop:
    # psycopg's async mode needs a selector loop; Windows defaults to Proactor.
    if sys.platform == "win32":
        return asyncio.SelectorEventLoop()
    return asyncio.new_event_loop()


def run[T](coro: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coro, loop_factory=loop_factory)
