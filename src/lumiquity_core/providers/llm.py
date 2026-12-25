from typing import Any, Protocol

from pydantic import BaseModel


class ModelGateway(Protocol):
    async def generate(
        self,
        *,
        role: str,
        messages: list[dict[str, str]],
        output_schema: type[BaseModel],
        tools: list[dict[str, Any]],
        budget: dict[str, int],
        trace_context: dict[str, str],
    ) -> BaseModel: ...
