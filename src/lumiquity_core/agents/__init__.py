"""Async agents receive only their own inputs and direct dependencies."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from ..models.agent import NodeOutput
from ..models.data import DataSnapshot
from ..providers import ModelGateway


@dataclass(frozen=True, slots=True)
class AgentContext:
    snapshot: DataSnapshot
    gateway: ModelGateway
    parents: Mapping[str, NodeOutput]
    locale: str = "en-US"


class Agent(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def version(self) -> str: ...

    async def run(self, context: AgentContext) -> NodeOutput: ...
