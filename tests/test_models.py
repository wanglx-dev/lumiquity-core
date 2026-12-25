import json
from pathlib import Path
from uuid import UUID

import pytest
from pydantic import ValidationError

from lumiquity_core import DataSnapshot, NodeOutput, ReportV1
from lumiquity_core.utils.serialization import canonical, digest

AT = "2026-01-02T17:00:00Z"
REF = str(UUID(int=1))


def snapshot():
    payload = canonical({"quote": "12.50"})
    return dict(
        id=str(UUID(int=2)),
        as_of=AT,
        last_complete_session="2026-01-02",
        security=dict(
            id=str(UUID(int=3)),
            ticker="TEST",
            name="Synthetic",
            region="US",
            currency="USD",
            exchange_mic="XNAS",
            cik=None,
            status="supported",
            security_type="common_stock",
            reason=None,
        ),
        price="12.50",
        price_at=AT,
        price_currency="USD",
        quality="sufficient",
        missing=[],
        adjustment="raw",
        calendar_version="synthetic",
        is_example=True,
        evidence=[
            dict(
                id=REF,
                provider="synthetic",
                source_url="https://example.org/",
                publisher="Synthetic",
                fetched_at=AT,
                available_at=AT,
                published_at=None,
                time_precision="instant",
                license_scope="synthetic",
                payload_json=payload,
                content_hash=digest(payload),
            )
        ],
        metrics=[
            dict(
                name="quote",
                status="available",
                value="12.50",
                unit="currency",
                currency="USD",
                input_refs=[REF],
                reason=None,
                algorithm_version="test",
            )
        ],
    )


def test_roundtrip():
    item = DataSnapshot.model_validate(snapshot())
    assert DataSnapshot.model_validate_json(item.canonical_json()) == item
    assert json.loads(item.model_dump_json())["price"] == "12.50"
    assert canonical({"b": 2, "a": "例"}) == '{"a":"例","b":2}'
    with pytest.raises(ValidationError):
        item.price = None


@pytest.mark.parametrize("bad", ["hash", "future", "reference", "duplicate", "price", "status"])
def test_invalid_snapshot(bad):
    data = snapshot()
    if bad == "hash":
        data["evidence"][0]["payload_json"] = "{}"
    elif bad == "future":
        data["evidence"][0]["available_at"] = "2027-01-01T00:00:00Z"
    elif bad == "reference":
        data["metrics"][0]["input_refs"] = [str(UUID(int=99))]
    elif bad == "duplicate":
        data["evidence"] *= 2
    elif bad == "price":
        data["price_at"] = None
    else:
        data["metrics"][0]["status"] = "unavailable"
    with pytest.raises(ValidationError):
        DataSnapshot.model_validate(data)


@pytest.mark.parametrize("model", [DataSnapshot, ReportV1])
def test_schema(model):
    path = Path(__file__).parents[1] / "schemas" / f"{model.__name__}.schema.json"
    assert model.model_json_schema() == json.loads(path.read_text())


def test_report():
    node = dict(
        status="skipped",
        summary="Synthetic",
        claims=[],
        risks=[],
        missing_inputs=[],
        assumptions=[],
        contradictions=[],
    )
    data = dict(
        id=REF,
        security=dict(name="Demo", ticker="TEST", exchange="XNAS", currency="USD"),
        research_scope="Test",
        snapshot=dict(
            id=REF,
            as_of=AT,
            price_type="unavailable",
            price_at=None,
            price_metric_id=None,
            financial_periods=[],
        ),
        assessment=dict(
            stance="insufficient",
            summary="No data",
            reasons=[],
            risks=[],
            evidence_quality="insufficient",
        ),
        sections={
            k: dict(**node, numbers=[])
            for k in ("fundamentals", "valuation", "news", "sentiment", "market")
        },
        debate=dict(bull=node, bear=node, unresolved_questions=[]),
        trade_plan=dict(
            status="unavailable",
            entry_conditions=[],
            exit_conditions=[],
            invalidation=[],
            assumptions=[],
        ),
        risk_checks=[],
        missing_data=[],
        citations=[],
        is_example=True,
    )
    assert ReportV1.model_validate(data).schema_version == "1.0"
    data["trade_plan"].update(
        status="available",
        entry_conditions=["a"],
        exit_conditions=["b"],
        invalidation=["c"],
        assumptions=["d"],
    )
    with pytest.raises(ValidationError, match="Insufficient evidence"):
        ReportV1.model_validate(data)
    with pytest.raises(ValidationError, match="Extra inputs"):
        NodeOutput.model_validate(dict(**node, unexpected=True))
