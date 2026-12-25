from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class Completion:
    content: str
    model: str
    usage: dict[str, int]
    request_id: str | None
    finish_reason: str


class CompletionTransport(Protocol):
    async def complete(self, payload: dict[str, Any], timeout: float) -> Completion: ...


class JSONTransport(Protocol):
    def get(self, url: str, params: dict[str, str], headers: dict[str, str]) -> Any: ...
