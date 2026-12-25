"""Offline, schema-checked fixtures. No prompt or trace logging."""

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel

from ..errors import ModelError
from ..utils.serialization import canonical, digest


class FakeGateway:
    """Repeated calls for a role return independent copies of its fixed response."""

    def __init__(self, responses: Mapping[str, BaseModel | Mapping[str, Any]] | None = None):
        self._responses = {
            role: value.model_dump_json() if isinstance(value, BaseModel) else canonical(value)
            for role, value in (responses or {}).items()
        }
        self.calls: list[str] = []

    @property
    def cache_key(self) -> str:
        return digest(canonical(self._responses))

    async def generate(
        self,
        *,
        role: str,
        messages: list[dict[str, str]],
        output_schema: type[BaseModel],
        tools: list[dict[str, Any]],
        budget: dict[str, int],
        trace_context: dict[str, str],
    ) -> BaseModel:
        self.calls.append(role)
        if tools:
            raise ModelError("FAKE_TOOLS_UNSUPPORTED")
        if role not in self._responses:
            raise ModelError("FAKE_RESPONSE_MISSING")
        return output_schema.model_validate_json(self._responses[role])
