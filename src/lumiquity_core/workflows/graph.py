"""Acyclic workflows with bounded concurrency and isolated parent values."""

import asyncio
from graphlib import CycleError, TopologicalSorter
from types import MappingProxyType
from uuid import uuid4

from ..agents import Agent, AgentContext
from ..errors import WorkflowError
from ..evidence import _check_node
from ..models.agent import NodeOutput
from ..models.data import DataSnapshot
from ..providers import ModelGateway
from .executor import LocalExecutor, NodeExecutor


class Workflow:
    def __init__(self, *, max_concurrency: int = 4) -> None:
        if max_concurrency < 1:
            raise WorkflowError("INVALID_CONCURRENCY")
        self._limit = max_concurrency
        self._agents: dict[str, Agent] = {}
        self._parents: dict[str, set[str]] = {}

    def add_node(self, name: str, agent: Agent) -> None:
        if not name.strip() or ":" in name or not agent.name.strip() or not agent.version.strip():
            raise WorkflowError("INVALID_NODE")
        if name in self._agents:
            raise WorkflowError("DUPLICATE_NODE")
        self._agents[name] = agent
        self._parents[name] = set()

    def add_edge(self, parent: str, child: str) -> None:
        if parent not in self._agents or child not in self._agents:
            raise WorkflowError("UNKNOWN_NODE")
        self._parents[child].add(parent)

    async def run(
        self,
        *,
        snapshot: DataSnapshot,
        gateway: ModelGateway,
        executor: NodeExecutor | None = None,
        locale: str = "en-US",
        cache_scope: str | None = None,
    ) -> dict[str, NodeOutput]:
        if not self._agents:
            raise WorkflowError("EMPTY_WORKFLOW")
        agents = self._agents.copy()
        parents = {name: sorted(deps) for name, deps in self._parents.items()}
        order = TopologicalSorter(parents)
        try:
            order.prepare()
        except CycleError:
            raise WorkflowError("WORKFLOW_CYCLE") from None

        snapshot = DataSnapshot.model_validate(snapshot.model_dump())
        snapshot_hash = snapshot.content_hash
        runner = executor if executor is not None else LocalExecutor()
        # An opaque gateway needs an explicit configuration identifier to allow replay.
        gateway_key = getattr(gateway, "cache_key", None)
        if not isinstance(gateway_key, str) or not gateway_key:
            gateway_key = cache_scope or str(uuid4())
        outputs: dict[str, NodeOutput] = {}

        async def execute(name: str) -> NodeOutput:
            agent = agents[name]
            upstream = {key: outputs[key].model_copy(deep=True) for key in parents[name]}
            context = AgentContext(snapshot, gateway, MappingProxyType(upstream), locale)
            inputs = {
                "snapshot_hash": snapshot_hash,
                "agent": agent.name,
                "parents": {k: v.model_dump(mode="json") for k, v in upstream.items()},
                "locale": locale,
                "gateway": gateway_key,
                "scope": cache_scope,
            }

            async def compute() -> NodeOutput:
                result = await agent.run(context)
                if not isinstance(result, NodeOutput):
                    raise WorkflowError("INVALID_NODE_OUTPUT")
                return _check_node(result, snapshot)

            # Persist unqualified IDs. Qualify exactly once, including on replay.
            raw = await runner.node(name, agent.version, inputs, compute)
            checked = _check_node(raw, snapshot)
            for claim in checked.claims:
                claim.claim_id = f"{name}:{claim.claim_id}"
            return checked

        pending: dict[asyncio.Task[NodeOutput], str] = {}
        ready: list[str] = []
        try:
            while order.is_active():
                ready.extend(sorted(order.get_ready(), reverse=True))
                while ready and len(pending) < self._limit:
                    name = ready.pop()
                    pending[asyncio.create_task(execute(name))] = name
                done, _ = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                for task in sorted(done, key=pending.__getitem__):
                    name = pending.pop(task)
                    outputs[name] = task.result()
                    order.done(name)
        finally:
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
        return {name: outputs[name] for name in agents}
