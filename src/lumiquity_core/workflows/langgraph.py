"""Embed a Core workflow as an async node in a caller-owned LangGraph graph."""

from collections.abc import Awaitable, Callable
from typing import NotRequired, TypedDict

from ..models.agent import NodeOutput
from ..models.data import DataSnapshot
from ..providers import ModelGateway
from .executor import NodeExecutor
from .graph import Workflow


class ResearchState(TypedDict):
    snapshot: DataSnapshot
    locale: NotRequired[str]
    outputs: NotRequired[dict[str, NodeOutput]]


def as_langgraph_node(
    workflow: Workflow,
    gateway: ModelGateway,
    *,
    executor: NodeExecutor | None = None,
    cache_scope: str | None = None,
) -> Callable[[ResearchState], Awaitable[dict[str, dict[str, NodeOutput]]]]:
    """Return only the outputs update. Tracing and persistence belong to the host."""

    async def node(state: ResearchState) -> dict[str, dict[str, NodeOutput]]:
        results = await workflow.run(
            snapshot=state["snapshot"],
            gateway=gateway,
            executor=executor,
            locale=state.get("locale", "en-US"),
            cache_scope=cache_scope,
        )
        return {"outputs": results}

    return node
