from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Claim(Contract):
    claim_id: str
    kind: Literal["fact", "inference", "scenario"]
    text: str
    evidence_ids: list[UUID]
    metric_ids: list[UUID]


class NodeOutput(Contract):
    status: Literal["completed", "skipped", "insufficient"]
    summary: str
    claims: list[Claim]
    risks: list[str]
    missing_inputs: list[str]
    assumptions: list[str]
    contradictions: list[str]
