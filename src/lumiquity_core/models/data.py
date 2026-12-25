"""Immutable normalized provider contracts; no task execution or model calls."""

import json
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID, uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from ..utils.serialization import canonical, digest


class Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class SecurityCandidate(Frozen):
    id: UUID
    ticker: str
    name: str
    exchange_mic: str | None
    currency: str
    region: str
    cik: str | None
    status: Literal["unverified", "supported", "unsupported"]
    reason: str | None
    security_type: str = "unknown"


class EvidenceItem(Frozen):
    id: UUID = Field(default_factory=uuid4)
    provider: str
    source_url: str
    publisher: str
    fetched_at: AwareDatetime
    published_at: AwareDatetime | None
    available_at: AwareDatetime
    time_precision: Literal["instant", "day", "unknown"]
    period_start: date | None = None
    period_end: date | None = None
    currency: str | None = None
    unit: str | None = None
    license_scope: str
    payload_json: str
    content_hash: str
    upstream_content_hash: str | None = None

    @model_validator(mode="after")
    def verify_content(self) -> "EvidenceItem":
        if digest(self.payload_json) != self.content_hash:
            raise ValueError("Evidence hash mismatch")
        json.loads(self.payload_json)
        if self.available_at < self.fetched_at:
            raise ValueError("Live observations cannot claim availability before collection")
        if self.published_at and self.published_at > self.available_at:
            raise ValueError("Evidence precedes publication")
        return self


class Bar(Frozen):
    session: date
    open: Decimal = Field(gt=0)
    high: Decimal = Field(gt=0)
    low: Decimal = Field(gt=0)
    close: Decimal = Field(gt=0)
    volume: int = Field(ge=0)

    @model_validator(mode="after")
    def prices(self) -> "Bar":
        if self.low > min(self.open, self.close) or self.high < max(self.open, self.close):
            raise ValueError("Invalid OHLC range")
        return self


class BarsResult(Frozen):
    provider: str
    ticker: str
    currency: str
    adjustment: Literal["raw", "split_dividend"]
    bars: tuple[Bar, ...]
    evidence: EvidenceItem


class FinancialFact(Frozen):
    name: str
    value: Decimal
    unit: str
    currency: str | None
    start: date | None
    end: date
    accession: str
    evidence: EvidenceItem


class FilingResult(Frozen):
    history: tuple[FinancialFact, ...] = ()
    disclosures: tuple[EvidenceItem, ...] = ()
    facts: tuple[FinancialFact, ...]
    missing: tuple[str, ...]


class NewsItem(Frozen):
    title: str
    evidence: EvidenceItem


class ComputedMetric(Frozen):
    name: str
    status: Literal["available", "unavailable"]
    value: Decimal | None
    unit: str
    currency: str | None = None
    reason: str | None
    algorithm_version: str
    window: int | None = None
    input_refs: tuple[UUID, ...]
    input_values: tuple[Decimal, ...] = ()

    @model_validator(mode="after")
    def availability(self) -> "ComputedMetric":
        if self.status == "available" and (
            self.value is None or self.reason or not self.input_refs
        ):
            raise ValueError("Available metrics need a value and evidence")
        if self.status == "unavailable" and (self.value is not None or not self.reason):
            raise ValueError("Unavailable metrics must have no value and explain why")
        return self


class DataSnapshot(Frozen):
    id: UUID
    security: SecurityCandidate
    as_of: AwareDatetime
    exchange_timezone: str = "America/New_York"
    last_complete_session: date
    calendar_version: str
    adjustment: str
    price: Decimal | None
    price_at: AwareDatetime | None
    price_currency: str
    evidence: tuple[EvidenceItem, ...]
    metrics: tuple[ComputedMetric, ...]
    missing: tuple[str, ...]
    quality: Literal["sufficient", "insufficient"]
    schema_version: str = "data-1.0"
    is_example: bool = False

    @model_validator(mode="after")
    def references(self) -> "DataSnapshot":
        if (
            self.security.status != "supported"
            or self.security.security_type != "common_stock"
            or self.security.currency != self.price_currency
        ):
            raise ValueError("Unconfirmed or inconsistent security")
        if self.price is not None and (
            self.price <= 0 or self.price_at is None or self.price_at > self.as_of
        ):
            raise ValueError("Invalid price reference")
        if len({m.name for m in self.metrics}) != len(self.metrics):
            raise ValueError("Duplicate metric name")
        if self.quality == "sufficient" and self.price is None:
            raise ValueError("Missing core price")
        ids = {e.id for e in self.evidence}
        if len(ids) != len(self.evidence):
            raise ValueError("Duplicate evidence")
        if any(e.available_at > self.as_of for e in self.evidence):
            raise ValueError("Future evidence")
        if any(not set(m.input_refs) <= ids for m in self.metrics):
            raise ValueError("Unknown metric evidence")
        if (self.price is None) != (self.price_at is None):
            raise ValueError("Missing price timestamp")
        return self

    def canonical_json(self) -> str:
        return canonical(self.model_dump(mode="json"))

    @property
    def content_hash(self) -> str:
        return digest(self.canonical_json())
