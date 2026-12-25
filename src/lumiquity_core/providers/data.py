from typing import Protocol

from ..models.data import (
    BarsResult,
    DataSnapshot,
    FilingResult,
    FinancialFact,
    NewsItem,
    SecurityCandidate,
)


class MarketDataProvider(Protocol):
    def bars(
        self,
        symbol: str,
        currency: str = "USD",
        mic: str | None = None,
        *,
        adjusted: bool = False,
        etf: bool = False,
    ) -> BarsResult: ...


class FinancialDataProvider(Protocol):
    def facts(self, security: SecurityCandidate) -> tuple[FinancialFact, ...]: ...


class FilingProvider(Protocol):
    def filings(self, cik: str) -> FilingResult: ...


class NewsProvider(Protocol):
    def news(self, symbol: str) -> tuple[NewsItem, ...]: ...


class SnapshotProvider(Protocol):
    def collect(self, candidate: SecurityCandidate) -> DataSnapshot: ...
