import asyncio
from importlib.metadata import requires

import pytest

from lumiquity_core import DataError, ModelError, ProviderError
from lumiquity_core.models.data import NewsItem
from lumiquity_core.providers import Completion, CompletionTransport, NewsProvider


class EmptyNews:
    def news(self, symbol: str) -> tuple[NewsItem, ...]:
        return ()


class OfflineTransport:
    async def complete(self, payload: dict, timeout: float) -> Completion:
        return Completion("{}", "fake", {}, None, "stop")


def test_offline():
    news: NewsProvider = EmptyNews()
    transport: CompletionTransport = OfflineTransport()
    assert news.news("TEST") == ()
    assert asyncio.run(transport.complete({}, 1)).content == "{}"


@pytest.mark.parametrize("error", [DataError, ModelError])
def test_errors(error):
    exc = error("OFFLINE", retryable=True)
    assert isinstance(exc, ProviderError) and exc.retryable and str(exc) == exc.code == "OFFLINE"


def test_runtime_dependencies():
    deps = requires("lumiquity-core")
    assert deps and len(deps) == 1 and deps[0].startswith("pydantic")


def test_isolated_import():
    import subprocess
    import sys

    script = """
import importlib.util, sys
def guard(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "sqlite3.connect", "subprocess.Popen"}:
        raise AssertionError(event)
sys.addaudithook(guard)
import lumiquity_core
import lumiquity_core.providers
assert all(name not in sys.modules for name in
           ("app", "sqlalchemy", "celery", "fastapi", "redis", "httpx", "langgraph"))
"""
    subprocess.run([sys.executable, "-I", "-B", "-c", script], check=True)
