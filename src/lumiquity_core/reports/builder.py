from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Literal, cast
from uuid import UUID

from ..errors import ReportValidationError
from ..evidence import _check_node, metric_id, skipped
from ..models.agent import NodeOutput
from ..models.data import DataSnapshot, EvidenceItem
from ..models.report import (
    Assessment,
    Citation,
    Debate,
    ReportNumber,
    ReportSection,
    ReportSecurity,
    ReportSnapshot,
    ReportV1,
    Sections,
    TradePlan,
)

type Figures = Callable[[EvidenceItem, list[str]], list[str]]
type Unit = Literal["currency", "percent", "ratio", "count", "shares"]


def _periods(items: Iterable[EvidenceItem]) -> list[str]:
    return sorted({f"{e.period_start}/{e.period_end}" for e in items if e.period_end})


def _unit(unit: str, currency: str | None, status: str) -> Unit:
    if currency:
        return "currency"
    if unit in ("percent", "count", "shares", "ratio"):
        return cast(Unit, unit)
    # ReportV1 historically maps untyped, unavailable amounts to ratio.
    if unit == "currency" and status == "unavailable":
        return "ratio"
    raise ReportValidationError("REPORT_UNSUPPORTED_UNIT")


class ReportBuilder:
    """Project one snapshot into V1 fields. Callers supply all research decisions."""

    def __init__(
        self,
        snapshot: DataSnapshot,
        *,
        price_evidence_ids: Sequence[UUID] | None = None,
        figures: Figures | None = None,
    ) -> None:
        self._snapshot = DataSnapshot.model_validate(snapshot.model_dump())
        self._sources = {e.id: e for e in self._snapshot.evidence}
        self._figures = figures
        self._price_refs = (
            list(price_evidence_ids)
            if price_evidence_ids is not None
            else [
                e.id
                for e in snapshot.evidence
                if e.unit == "OHLCV/raw" and snapshot.price is not None
            ]
        )
        if (
            bool(self._price_refs) != (snapshot.price is not None)
            or not set(self._price_refs) <= self._sources.keys()
            or len(set(self._price_refs)) != len(self._price_refs)
        ):
            raise ReportValidationError("REPORT_PRICE_EVIDENCE")
        if snapshot.price is not None and any(
            m.name in {"price", "daily_close"} for m in snapshot.metrics
        ):
            raise ReportValidationError("REPORT_AMBIGUOUS_PRICE")

    def _header(self) -> tuple[ReportSecurity, ReportSnapshot]:
        s = self._snapshot
        return (
            ReportSecurity(
                name=s.security.name,
                ticker=s.security.ticker,
                exchange=s.security.exchange_mic or "",
                currency=s.price_currency,
            ),
            ReportSnapshot(
                id=s.id,
                as_of=s.as_of,
                price_type="daily_close" if s.price is not None else "unavailable",
                price_at=s.price_at,
                price_metric_id=metric_id(s, "price") if s.price is not None else None,
                financial_periods=_periods(s.evidence),
            ),
        )

    def _numbers(self) -> list[ReportNumber]:
        s = self._snapshot
        numbers = []
        for m in s.metrics:
            periods = _periods(self._sources[ref] for ref in m.input_refs)
            numbers.append(
                ReportNumber(
                    id=metric_id(s, m.name),
                    name=m.name,
                    status=m.status,
                    value=m.value,
                    unit=_unit(m.unit, m.currency, m.status),
                    currency=m.currency,
                    period="; ".join(periods) or str(s.last_complete_session),
                    as_of=s.as_of,
                    evidence_ids=list(m.input_refs),
                    inputs=list(m.input_refs),
                    algorithm_version=m.algorithm_version if m.input_refs else None,
                    assumptions=[],
                    unavailable_reason=m.reason,
                )
            )
        if s.price is not None and s.price_at is not None:
            numbers.append(
                ReportNumber(
                    id=metric_id(s, "price"),
                    name="daily_close",
                    status="available",
                    value=s.price,
                    unit="currency",
                    currency=s.price_currency,
                    period=str(s.last_complete_session),
                    as_of=s.price_at,
                    evidence_ids=self._price_refs,
                    algorithm_version=None,
                    inputs=[],
                    assumptions=[],
                    unavailable_reason=None,
                )
            )
        return numbers

    def _citations(self, sections: Sections, debate: Debate) -> list[Citation]:
        locations: dict[UUID, set[str]] = defaultdict(set)
        refs: dict[UUID, list[UUID]] = {}
        parts: list[ReportSection] = [getattr(sections, k) for k in Sections.model_fields]
        for part in parts:
            for number in part.numbers:
                refs[number.id] = number.evidence_ids
                for ref in number.evidence_ids + number.inputs:
                    locations[ref].add(str(number.id))
        nodes: list[NodeOutput] = [*parts, debate.bull, debate.bear]
        for node in nodes:
            for claim in node.claims:
                for ref in claim.evidence_ids:
                    locations[ref].add(claim.claim_id)
                for mid in claim.metric_ids:
                    for ref in refs[mid]:
                        locations[ref].add(claim.claim_id)
        result = []
        for eid, where in locations.items():
            source = self._sources[eid]
            result.append(
                Citation(
                    evidence_id=eid,
                    snapshot_id=self._snapshot.id,
                    source_url=source.source_url,
                    publisher=source.publisher,
                    published_at=source.published_at,
                    available_at=source.available_at,
                    content_hash=source.content_hash,
                    locations=sorted(where),
                    headline_figures=self._figures(source, sorted(where)) if self._figures else [],
                )
            )
        return result

    def build(
        self,
        *,
        report_id: UUID,
        research_scope: str,
        outputs: Mapping[str, NodeOutput],
        metric_sections: Mapping[str, str],
        assessment: Assessment,
        debate: Debate | None = None,
        trade_plan: TradePlan | None = None,
        risk_checks: Sequence[str] = (),
        missing_data: Sequence[str] | None = None,
    ) -> ReportV1:
        s = self._snapshot
        names = Sections.model_fields.keys()
        if (
            not outputs.keys() <= names
            or set(metric_sections) != {m.name for m in s.metrics}
            or not set(metric_sections.values()) <= names
        ):
            raise ReportValidationError("REPORT_SECTION_MAPPING")
        grouped: dict[str, list[ReportNumber]] = defaultdict(list)
        for number in self._numbers():
            grouped[metric_sections.get(number.name, "market")].append(number)
        parts = {}
        missing = set(s.missing).union(missing_data or ())
        for key in names:
            node = _check_node(outputs[key], s) if key in outputs else skipped("No output")
            if key in outputs and missing_data is None:
                missing.update(node.missing_inputs)
            if node.status == "skipped" and any(n.status == "available" for n in grouped[key]):
                node.status = "insufficient"
            parts[key] = ReportSection(**node.model_dump(), numbers=grouped[key])
        sections = Sections.model_validate(parts)
        if debate is None:
            debate = Debate(
                bull=skipped("No output"), bear=skipped("No output"), unresolved_questions=[]
            )
        else:
            debate = Debate(
                bull=_check_node(debate.bull, s),
                bear=_check_node(debate.bear, s),
                unresolved_questions=debate.unresolved_questions,
            )
            if missing_data is None:
                missing.update(debate.bull.missing_inputs + debate.bear.missing_inputs)
        plan = trade_plan or TradePlan(
            status="unavailable",
            entry_conditions=[],
            exit_conditions=[],
            invalidation=[],
            assumptions=[],
        )
        security, header = self._header()
        return ReportV1(
            id=report_id,
            research_scope=research_scope,
            security=security,
            snapshot=header,
            assessment=Assessment.model_validate(assessment.model_dump()),
            sections=sections,
            debate=debate,
            trade_plan=TradePlan.model_validate(plan.model_dump()),
            risk_checks=list(risk_checks),
            missing_data=sorted(missing),
            citations=self._citations(sections, debate),
            is_example=s.is_example,
        )

    def validate(self, report: ReportV1) -> ReportV1:
        """Recheck mutable fields, then compare source-derived values and references."""
        checked = ReportV1.model_validate(report.model_dump())
        if (
            (checked.security, checked.snapshot) != self._header()
            or checked.is_example != self._snapshot.is_example
            or not set(self._snapshot.missing) <= set(checked.missing_data)
        ):
            raise ReportValidationError("REPORT_SNAPSHOT_MISMATCH")
        actual = {
            n.id: n for key in Sections.model_fields for n in getattr(checked.sections, key).numbers
        }
        if actual != {n.id: n for n in self._numbers()}:
            raise ReportValidationError("REPORT_NUMERIC_MISMATCH")
        for key in Sections.model_fields:
            _check_node(getattr(checked.sections, key), self._snapshot)
        for node in (checked.debate.bull, checked.debate.bear):
            _check_node(node, self._snapshot)
        citations = self._citations(checked.sections, checked.debate)
        if {c.evidence_id: c for c in checked.citations} != {c.evidence_id: c for c in citations}:
            raise ReportValidationError("REPORT_CITATION_MISMATCH")
        return checked


def validate_report(
    snapshot: DataSnapshot,
    report: ReportV1,
    *,
    price_evidence_ids: Sequence[UUID] | None = None,
    figures: Figures | None = None,
) -> ReportV1:
    return ReportBuilder(snapshot, price_evidence_ids=price_evidence_ids, figures=figures).validate(
        report
    )
