"""A deterministic offline example with two independent observations and a join."""

import argparse
import asyncio
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid5

from ..agents import AgentContext
from ..evidence import metric_id
from ..models.agent import Claim, NodeOutput
from ..models.data import ComputedMetric, DataSnapshot, EvidenceItem, SecurityCandidate
from ..models.report import Assessment, ReportV1
from ..reports import ReportBuilder
from ..utils.serialization import canonical, digest
from ..workflows import FileCheckpointStore, LocalExecutor, Workflow
from . import FakeGateway


def synthetic_snapshot() -> DataSnapshot:
    """Create a fictional quote and one disclosed amount with fixed identifiers."""
    at = datetime(2025, 4, 1, 21, tzinfo=UTC)

    def source(index: int, unit: str, payload: dict[str, str]) -> EvidenceItem:
        raw = canonical(payload)
        return EvidenceItem(
            id=UUID(int=index),
            provider="synthetic",
            source_url=f"https://example.org/fixtures/{index}",
            publisher="Demo Lab",
            fetched_at=at,
            published_at=at,
            available_at=at,
            time_precision="instant",
            period_start=date(2025, 1, 1) if unit == "USD" else None,
            period_end=date(2025, 3, 31) if unit == "USD" else None,
            unit=unit,
            currency="USD",
            license_scope="synthetic",
            payload_json=raw,
            content_hash=digest(raw),
        )

    quote = source(1, "OHLCV/raw", {"close": "12.50"})
    disclosure = source(2, "USD", {"sales": "840.00"})
    sales = ComputedMetric(
        name="sales",
        status="available",
        value=Decimal("840.00"),
        unit="currency",
        currency="USD",
        reason=None,
        algorithm_version="identity-v1",
        input_refs=(disclosure.id,),
    )
    return DataSnapshot(
        id=UUID(int=3),
        security=SecurityCandidate(
            id=UUID(int=4),
            ticker="DEMO",
            name="Example Workshop",
            exchange_mic="XNAS",
            currency="USD",
            region="US",
            cik=None,
            status="supported",
            reason=None,
            security_type="common_stock",
        ),
        as_of=at,
        last_complete_session=at.date(),
        calendar_version="demo",
        adjustment="raw",
        price=Decimal("12.50"),
        price_at=at,
        price_currency="USD",
        evidence=(quote, disclosure),
        metrics=(sales,),
        missing=("prior period",),
        quality="insufficient",
        is_example=True,
    )


def observation(s: DataSnapshot, index: int, metric: str, text: str) -> NodeOutput:
    return NodeOutput(
        status="completed",
        summary=text,
        claims=[
            Claim(
                claim_id="item",
                kind="fact",
                text=text,
                evidence_ids=[s.evidence[index].id],
                metric_ids=[metric_id(s, metric)],
            )
        ],
        risks=[],
        missing_inputs=[],
        assumptions=[],
        contradictions=[],
    )


@dataclass(frozen=True)
class Observation:
    name: str
    version: str = "1"

    async def run(self, context: AgentContext) -> NodeOutput:
        response = await context.gateway.generate(
            role=self.name,
            messages=[],
            output_schema=NodeOutput,
            tools=[],
            budget={},
            trace_context={},
        )
        return NodeOutput.model_validate(response)


class Summary:
    name = "summary"
    version = "1"

    async def run(self, context: AgentContext) -> NodeOutput:
        return NodeOutput(
            status="insufficient",
            summary=" ".join(item.summary for item in context.parents.values()),
            claims=[],
            risks=[],
            missing_inputs=list(context.snapshot.missing),
            assumptions=[],
            contradictions=[],
        )


async def run_demo(directory: Path | None = None) -> tuple[ReportV1, list[str]]:
    snapshot = synthetic_snapshot()
    gateway = FakeGateway(
        {
            "quote": observation(snapshot, 0, "price", "One daily close is recorded."),
            "sales": observation(snapshot, 1, "sales", "One sales period is recorded."),
        }
    )
    flow = Workflow(max_concurrency=2)
    flow.add_node("quote", Observation("quote"))
    flow.add_node("sales", Observation("sales"))
    flow.add_node("summary", Summary())
    flow.add_edge("quote", "summary")
    flow.add_edge("sales", "summary")
    store = FileCheckpointStore(directory) if directory is not None else None
    results = await flow.run(snapshot=snapshot, gateway=gateway, executor=LocalExecutor(store))
    summary = results["summary"]
    builder = ReportBuilder(snapshot)
    report = builder.build(
        report_id=uuid5(snapshot.id, "offline-demo"),
        research_scope="Synthetic example. No investment recommendation.",
        outputs={"fundamentals": results["sales"], "market": results["quote"]},
        metric_sections={"sales": "fundamentals"},
        assessment=Assessment(
            stance="insufficient",
            summary=summary.summary,
            reasons=summary.missing_inputs,
            risks=[],
            evidence_quality="insufficient",
        ),
    )
    return builder.validate(report), gateway.calls


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoints", type=Path, help="Optional trusted local directory")
    args = parser.parse_args()
    report, calls = asyncio.run(run_demo(args.checkpoints))
    print(report.model_dump_json(indent=2))
    print(f"FakeGateway calls: {len(calls)}", file=sys.stderr)


if __name__ == "__main__":
    main()
