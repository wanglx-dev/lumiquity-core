"""Snapshot-bound reference checks independent of prompts and model providers."""

from collections.abc import Callable, Set
from uuid import UUID, uuid5

from ..errors import EvidenceError
from ..models.agent import NodeOutput
from ..models.data import DataSnapshot

type EvidencePolicy = Callable[[NodeOutput, DataSnapshot], None]


def metric_id(snapshot: DataSnapshot, name: str) -> UUID:
    return uuid5(snapshot.id, name)


def skipped(reason: str) -> NodeOutput:
    return NodeOutput(
        status="skipped",
        summary=reason,
        claims=[],
        risks=[],
        missing_inputs=[reason],
        assumptions=[],
        contradictions=[],
    )


def validate_output(
    output: NodeOutput,
    snapshot: DataSnapshot,
    *,
    allowed_evidence_ids: Set[UUID] | None = None,
    namespace: str | None = None,
    policy: EvidencePolicy | None = None,
) -> NodeOutput:
    """Return a validated copy. A caller policy may reject but cannot rewrite the result."""
    snapshot = DataSnapshot.model_validate(snapshot.model_dump(mode="python"))
    node = _check_node(output, snapshot, allowed_evidence_ids)
    if policy is not None:
        policy(node.model_copy(deep=True), snapshot)
    if namespace:
        for claim in node.claims:
            claim.claim_id = f"{namespace}:{claim.claim_id}"
    return node


def _check_node(
    output: NodeOutput, snapshot: DataSnapshot, allowed_evidence_ids: Set[UUID] | None = None
) -> NodeOutput:
    """Internal check for a snapshot already validated by the caller."""
    node = NodeOutput.model_validate(output.model_dump(include=set(NodeOutput.model_fields)))
    allowed = {item.id for item in snapshot.evidence}
    if allowed_evidence_ids is not None:
        allowed.intersection_update(allowed_evidence_ids)
    metrics = {metric_id(snapshot, m.name): m.status for m in snapshot.metrics}
    if snapshot.price is not None:
        price = metric_id(snapshot, "price")
        if price in metrics:
            raise EvidenceError("AGENT_AMBIGUOUS_METRIC")
        metrics[price] = "available"
    if node.status == "skipped" and node.claims:
        raise EvidenceError("AGENT_UNSUPPORTED_CLAIM")
    seen: set[str] = set()
    for claim in node.claims:
        if not claim.claim_id.strip():
            raise EvidenceError("AGENT_INVALID_CLAIM_ID")
        if claim.claim_id in seen:
            raise EvidenceError("AGENT_DUPLICATE_CLAIM")
        seen.add(claim.claim_id)
        if not claim.evidence_ids and not claim.metric_ids:
            raise EvidenceError("AGENT_UNSUPPORTED_CLAIM")
        if not set(claim.evidence_ids) <= allowed or not set(claim.metric_ids) <= metrics.keys():
            raise EvidenceError("AGENT_UNKNOWN_REFERENCE")
        if any(metrics[mid] != "available" for mid in claim.metric_ids):
            raise EvidenceError("AGENT_UNAVAILABLE_METRIC")
        if claim.kind == "fact" and not claim.evidence_ids:
            raise EvidenceError("AGENT_UNSUPPORTED_CLAIM")
        if claim.kind == "scenario" and not any(s.strip() for s in node.assumptions):
            raise EvidenceError("AGENT_INVALID_PLAN")
    return node
