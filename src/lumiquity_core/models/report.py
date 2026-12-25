from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, HttpUrl, field_serializer, model_validator

from .agent import Contract, NodeOutput


class ReportSecurity(Contract):
    name: str
    ticker: str
    exchange: str
    currency: str


class ReportSnapshot(Contract):
    id: UUID
    as_of: AwareDatetime
    price_type: Literal["daily_close", "delayed", "realtime", "unavailable"]
    price_at: AwareDatetime | None
    price_metric_id: UUID | None
    financial_periods: list[str]


class Assessment(Contract):
    stance: Literal["watch", "wait", "avoid", "insufficient"]
    summary: str
    reasons: list[str]
    risks: list[str]
    evidence_quality: Literal["complete", "partial", "insufficient"]


class ReportNumber(Contract):
    id: UUID
    name: str = Field(min_length=1)
    status: Literal["available", "unavailable"]
    value: Decimal | None = Field(allow_inf_nan=False)
    unit: Literal["currency", "percent", "ratio", "count", "shares"]
    currency: str | None = Field(pattern=r"^[A-Z]{3}$")
    period: str = Field(min_length=1)
    as_of: AwareDatetime
    evidence_ids: list[UUID]
    algorithm_version: str | None
    inputs: list[UUID]
    assumptions: list[str]
    unavailable_reason: str | None

    @field_serializer("value")
    def decimal_as_string(self, value: Decimal | None) -> str | None:
        return str(value) if value is not None else None

    @model_validator(mode="after")
    def validate_value(self) -> "ReportNumber":
        if self.status == "unavailable":
            if self.value is not None or not self.unavailable_reason:
                raise ValueError("Unavailable numbers require null value and a reason")
        else:
            if self.value is None or not self.evidence_ids or self.unavailable_reason:
                raise ValueError("Available numbers require a value and source evidence")
            if self.unit == "currency" and self.currency is None:
                raise ValueError("Currency amounts require an explicit currency")
            if self.unit in {"count", "shares"} and self.value < 0:
                raise ValueError("Counts cannot be negative")
            if self.unit == "count" and self.value != self.value.to_integral_value():
                raise ValueError("Counts must be integral")
        if self.unit != "currency" and self.currency is not None:
            raise ValueError("Non-currency metrics must not carry currency")
        if bool(self.algorithm_version) != bool(self.inputs):
            raise ValueError("Computed numbers require algorithm version and evidence inputs")
        return self


class ReportSection(NodeOutput):
    numbers: list[ReportNumber]


class Sections(Contract):
    fundamentals: ReportSection
    valuation: ReportSection
    news: ReportSection
    sentiment: ReportSection
    market: ReportSection


class Debate(Contract):
    bull: NodeOutput
    bear: NodeOutput
    unresolved_questions: list[str]


class TradePlan(Contract):
    status: Literal["available", "unavailable"]
    entry_conditions: list[str]
    exit_conditions: list[str]
    invalidation: list[str]
    assumptions: list[str]

    @model_validator(mode="after")
    def no_stale_conditions(self) -> "TradePlan":
        if self.status == "unavailable" and (
            self.entry_conditions or self.exit_conditions or self.invalidation
        ):
            raise ValueError("Unavailable plans must not retain actionable conditions")
        return self


class Citation(Contract):
    evidence_id: UUID
    snapshot_id: UUID
    source_url: HttpUrl
    publisher: str
    published_at: AwareDatetime | None
    available_at: AwareDatetime
    content_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    locations: list[str]
    headline_figures: list[str] = Field(default_factory=list, max_length=3)


class ReportV1(Contract):
    id: UUID
    security: ReportSecurity
    research_scope: str
    snapshot: ReportSnapshot
    assessment: Assessment
    sections: Sections
    debate: Debate
    trade_plan: TradePlan
    risk_checks: list[str]
    missing_data: list[str]
    citations: list[Citation]
    schema_version: Literal["1.0"] = "1.0"
    is_example: bool = False

    @model_validator(mode="after")
    def insufficient_cannot_have_trade_plan(self) -> "ReportV1":
        if self.assessment.stance == "insufficient" and self.trade_plan.status == "available":
            raise ValueError("Insufficient evidence cannot produce an actionable trade plan")
        return self

    @model_validator(mode="after")
    def validate_evidence(self) -> "ReportV1":
        sections = [
            self.sections.fundamentals,
            self.sections.valuation,
            self.sections.news,
            self.sections.sentiment,
            self.sections.market,
        ]
        nodes = [*sections, self.debate.bull, self.debate.bear]
        citations = {item.evidence_id: item for item in self.citations}
        if len(citations) != len(self.citations):
            raise ValueError("Duplicate evidence IDs")
        for citation in self.citations:
            if citation.snapshot_id != self.snapshot.id:
                raise ValueError("Evidence belongs to a different snapshot")
            if citation.available_at > self.snapshot.as_of:
                raise ValueError("Evidence was not available at snapshot time")
            if citation.published_at and citation.published_at > citation.available_at:
                raise ValueError("Evidence cannot be available before publication")
        numbers = [number for section in sections for number in section.numbers]
        metrics = {number.id: number for number in numbers}
        if len(metrics) != len(numbers):
            raise ValueError("Duplicate metric IDs")
        claims = [claim for node in nodes for claim in node.claims]
        if len({claim.claim_id for claim in claims}) != len(claims):
            raise ValueError("Duplicate claim IDs")
        for number in numbers:
            if number.as_of > self.snapshot.as_of:
                raise ValueError("Metric exceeds snapshot cutoff")
            if not set(number.evidence_ids + number.inputs) <= citations.keys():
                raise ValueError("Unknown numeric evidence reference")
        for node in nodes:
            if node.status == "skipped" and node.claims:
                raise ValueError("Skipped nodes cannot publish claims")
            for claim in node.claims:
                if not set(claim.evidence_ids) <= citations.keys():
                    raise ValueError("Unknown claim evidence reference")
                if not set(claim.metric_ids) <= metrics.keys():
                    raise ValueError("Unknown claim metric reference")
                if any(metrics[mid].status != "available" for mid in claim.metric_ids):
                    raise ValueError("Claims cannot reference unavailable numbers")
                if claim.kind in {"fact", "inference"} and not (
                    claim.evidence_ids or claim.metric_ids
                ):
                    raise ValueError("Facts require evidence or sourced metrics")
                if claim.kind == "scenario" and not node.assumptions:
                    raise ValueError("Scenarios require explicit assumptions")
        valid_locations = {claim.claim_id for claim in claims} | {str(n.id) for n in numbers}
        for citation in self.citations:
            if not citation.locations or not set(citation.locations) <= valid_locations:
                raise ValueError("Citation locations must point to report claims or metrics")
            for location in citation.locations:
                linked_claim = next((c for c in claims if c.claim_id == location), None)
                linked_number = next((n for n in numbers if str(n.id) == location), None)
                refs = (
                    set(linked_number.evidence_ids + linked_number.inputs)
                    if linked_number
                    else set()
                )
                if linked_claim:
                    refs.update(linked_claim.evidence_ids)
                    for mid in linked_claim.metric_ids:
                        refs.update(metrics[mid].evidence_ids)
                if citation.evidence_id not in refs:
                    raise ValueError("Citation location does not actually reference this evidence")
        for number in numbers:
            for eid in set(number.evidence_ids + number.inputs):
                if str(number.id) not in citations[eid].locations:
                    raise ValueError("Numeric evidence must identify its report location")
        for claim in claims:
            for eid in claim.evidence_ids:
                if claim.claim_id not in citations[eid].locations:
                    raise ValueError("Claim evidence must identify its report location")
        if self.snapshot.price_type == "unavailable":
            if (
                self.snapshot.price_at is not None
                or self.snapshot.price_metric_id is not None
                or self.trade_plan.status == "available"
            ):
                raise ValueError("Unavailable price cannot retain a price time or trade plan")
        elif self.snapshot.price_at is None or self.snapshot.price_at > self.snapshot.as_of:
            raise ValueError("Price requires a timestamp within the snapshot cutoff")
        if self.snapshot.price_type != "unavailable":
            price = (
                metrics.get(self.snapshot.price_metric_id)
                if self.snapshot.price_metric_id
                else None
            )
            if (
                price is None
                or price.status != "available"
                or price.unit != "currency"
                or price.currency != self.security.currency
                or price.value is None
                or price.value <= 0
                or price.as_of != self.snapshot.price_at
            ):
                raise ValueError(
                    "Price must reference a positive sourced amount in security currency"
                )
        for section in sections:
            if section.status == "skipped" and any(
                n.status == "available" for n in section.numbers
            ):
                raise ValueError("Skipped sections cannot publish available numbers")
        if self.assessment.stance != "insufficient" and (
            self.snapshot.price_type == "unavailable"
            or not self.snapshot.financial_periods
            or self.sections.fundamentals.status != "completed"
            or self.assessment.evidence_quality == "insufficient"
        ):
            raise ValueError("Missing core evidence requires insufficient assessment")
        if self.trade_plan.status == "available" and (
            not self.trade_plan.entry_conditions
            or not self.trade_plan.exit_conditions
            or not self.trade_plan.invalidation
            or not self.trade_plan.assumptions
        ):
            raise ValueError("Available plans require conditions, invalidation and assumptions")
        return self
