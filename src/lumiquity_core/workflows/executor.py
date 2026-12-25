"""Content-addressed reuse for completed local computations."""

from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, ValidationError

from ..errors import CheckpointError
from ..models.agent import NodeOutput
from ..utils.serialization import canonical, digest
from .checkpoint import CheckpointStore, InMemoryCheckpointStore


class NodeExecutor(Protocol):
    async def node(
        self,
        name: str,
        version: str,
        inputs: dict[str, Any],
        compute: Callable[[], Awaitable[NodeOutput]],
    ) -> NodeOutput: ...


class _Record(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    output: NodeOutput
    checksum: str


class LocalExecutor:
    """Keep a single instance across runs, or pass a shared checkpoint store."""

    def __init__(self, store: CheckpointStore | None = None) -> None:
        self.store = store if store is not None else InMemoryCheckpointStore()

    async def node(
        self,
        name: str,
        version: str,
        inputs: dict[str, Any],
        compute: Callable[[], Awaitable[NodeOutput]],
    ) -> NodeOutput:
        key = digest(canonical({"format": 1, "node": name, "version": version, "inputs": inputs}))
        saved = self.store.load(key)
        if saved is not None:
            try:
                record = _Record.model_validate_json(saved)
            except ValidationError:
                raise CheckpointError("INVALID_CHECKPOINT") from None
            if record.key != key or record.checksum != digest(record.output.model_dump_json()):
                raise CheckpointError("INVALID_CHECKPOINT")
            return record.output
        output = await compute()
        record = _Record(key=key, output=output, checksum=digest(output.model_dump_json()))
        self.store.save(key, record.model_dump_json())
        return output
