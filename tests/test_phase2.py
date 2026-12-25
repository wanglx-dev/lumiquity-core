from decimal import Decimal
from uuid import UUID, uuid5

import pytest
from pydantic import ValidationError
from test_models import snapshot

from lumiquity_core import (
    Claim,
    DataSnapshot,
    EvidenceError,
    NodeOutput,
    ReportBuilder,
    ReportV1,
    ReportValidationError,
    validate_output,
    validate_report,
)
from lumiquity_core.evidence import metric_id, skipped
from lumiquity_core.models.report import Assessment, Debate

REF = UUID(int=1)
UNKNOWN = UUID(int=999)


@pytest.fixture
def data():
    raw = snapshot()
    raw["evidence"][0]["unit"] = "OHLCV/raw"
    raw["missing"] = ["source gap"]
    return DataSnapshot.model_validate(raw)


@pytest.fixture
def node(data):
    return NodeOutput(
        status="completed",
        summary="demo",
        risks=[],
        assumptions=[],
        missing_inputs=["node gap"],
        contradictions=[],
        claims=[
            Claim(claim_id="direct", kind="fact", text="demo", evidence_ids=[REF], metric_ids=[]),
            Claim(
                claim_id="indirect",
                kind="inference",
                text="demo",
                evidence_ids=[],
                metric_ids=[metric_id(data, "quote")],
            ),
        ],
    )


def build(data, node, *, builder=None, **changes):
    args = dict(
        report_id=UUID(int=42),
        research_scope="test",
        outputs={"market": node},
        metric_sections={"quote": "market"},
        assessment=Assessment(
            stance="insufficient",
            summary="incomplete",
            reasons=[],
            risks=[],
            evidence_quality="insufficient",
        ),
    )
    return (builder or ReportBuilder(data)).build(**(args | changes))


def test_copy_policy_and_namespacing(data, node):
    def check(copy, s):
        assert s == data
        copy.claims.clear()

    result = validate_output(node, data, namespace="demo", policy=check)
    assert result.claims[0].claim_id == "demo:direct"
    assert node.claims[0].claim_id == "direct"
    assert metric_id(data, "quote") == uuid5(data.id, "quote")
    assert skipped("gap").missing_inputs == ["gap"]


@pytest.mark.parametrize(
    "case,code",
    [
        ("duplicate", "DUPLICATE_CLAIM"),
        ("skip", "UNSUPPORTED_CLAIM"),
        ("fact", "UNSUPPORTED_CLAIM"),
        ("empty", "UNSUPPORTED_CLAIM"),
        ("unknown", "UNKNOWN_REFERENCE"),
        ("foreign", "UNKNOWN_REFERENCE"),
        ("scenario", "INVALID_PLAN"),
        ("blank", "INVALID_CLAIM_ID"),
    ],
)
def test_bad_claim(data, node, case, code):
    first, second = node.claims
    if case == "duplicate":
        second.claim_id = first.claim_id
    elif case == "skip":
        node.status = "skipped"
    elif case == "fact":
        second.kind = "fact"
    elif case == "empty":
        second.metric_ids = []
    elif case == "unknown":
        first.evidence_ids = [UNKNOWN]
    elif case == "foreign":
        second.metric_ids = [UNKNOWN]
    elif case == "scenario":
        first.kind = "scenario"
        node.assumptions = [" "]
    else:
        first.claim_id = " "
    with pytest.raises(EvidenceError, match="AGENT_" + code):
        validate_output(node, data, allowed_evidence_ids={REF, UNKNOWN})


def test_restrict(data, node):
    with pytest.raises(EvidenceError, match="UNKNOWN_REFERENCE"):
        validate_output(node, data, allowed_evidence_ids=set())

    def reject(*args):
        raise EvidenceError("CUSTOM_POLICY")

    with pytest.raises(EvidenceError, match="CUSTOM_POLICY"):
        validate_output(node, data, policy=reject)


def test_unavailable(data, node):
    raw = data.model_dump()
    raw["metrics"][0].update(status="unavailable", value=None, reason="missing")
    s = DataSnapshot.model_validate(raw)
    with pytest.raises(EvidenceError, match="UNAVAILABLE_METRIC"):
        validate_output(node, s)
    node.claims.pop()
    report = build(s, node)
    assert report.sections.market.numbers[0].unavailable_reason == "missing"
    assert validate_report(s, report) == report


def test_report_roundtrip(data, node):
    r = build(data, node)
    nums = r.sections.market.numbers
    assert [n.value for n in nums] == [Decimal("12.50")] * 2
    assert r.snapshot.price_metric_id == metric_id(data, "price")
    assert r.citations[0].locations == sorted(["direct", "indirect", *(str(n.id) for n in nums)])
    assert r.missing_data == ["node gap", "source gap"]
    assert r.trade_plan.status == "unavailable"
    assert validate_report(data, ReportV1.model_validate_json(r.model_dump_json())) == r
    assert build(data, node).model_dump_json() == r.model_dump_json()
    assert build(data, node, missing_data=[]).missing_data == ["source gap"]


def test_debate(data, node):
    bull = validate_output(node, data, namespace="left")
    r = build(data, node, debate=Debate(bull=bull, bear=skipped("gap"), unresolved_questions=[]))
    assert "left:indirect" in r.citations[0].locations
    assert "gap" in r.missing_data
    with pytest.raises(ValidationError, match="Duplicate claim"):
        build(data, node, debate=Debate(bull=node, bear=skipped("gap"), unresolved_questions=[]))


@pytest.mark.parametrize(
    "case",
    [
        "ticker",
        "example",
        "missing",
        "cutoff",
        "value",
        "reason",
        "period",
        "price",
        "algorithm",
        "publisher",
        "hash",
        "url",
        "locations",
        "headline",
    ],
)
def test_tampering(data, node, case):
    r = build(data, node)
    number, price = r.sections.market.numbers
    citation = r.citations[0]
    if case == "ticker":
        r.security.ticker = "OTHER"
    elif case == "example":
        r.is_example = False
    elif case == "missing":
        r.missing_data = []
    elif case == "cutoff":
        r.snapshot.as_of = r.snapshot.as_of.replace(year=2030)
    elif case == "value":
        number.value = Decimal("99")
    elif case == "reason":
        number.assumptions = ["unsupported"]
    elif case == "period":
        number.period = "other"
    elif case == "price":
        price.value = Decimal("90")
    elif case == "algorithm":
        number.algorithm_version = "other"
    elif case == "publisher":
        citation.publisher = "other"
    elif case == "hash":
        citation.content_hash = "a" * 64
    elif case == "url":
        from pydantic import HttpUrl

        citation.source_url = HttpUrl("https://example.org/other")
    elif case == "locations":
        citation.locations.remove("indirect")
    else:
        citation.headline_figures = ["99"]
    with pytest.raises(ReportValidationError):
        validate_report(data, r)


def test_unpriced_and_unsupported(data, node):
    raw = data.model_dump()
    raw.update(price=None, price_at=None, quality="insufficient")
    s = DataSnapshot.model_validate(raw)
    report = build(s, node)
    assert report.snapshot.price_type == "unavailable"
    assert validate_report(s, report) == report
    with pytest.raises(ReportValidationError, match="PRICE_EVIDENCE"):
        ReportBuilder(s, price_evidence_ids=[REF])
    with pytest.raises(ReportValidationError, match="SECTION_MAPPING"):
        build(data, node, metric_sections={})


def test_price_sources_and_figures(node):
    s = DataSnapshot.model_validate(snapshot())
    for refs in [None, [], [UNKNOWN], [REF, REF]]:
        with pytest.raises(ReportValidationError, match="PRICE_EVIDENCE"):
            ReportBuilder(s, price_evidence_ids=refs)
    builder = ReportBuilder(s, price_evidence_ids=[REF], figures=lambda item, loc: ["12.50"])
    r = build(s, node, builder=builder)
    assert builder.validate(r) == r
    with pytest.raises(ReportValidationError, match="CITATION"):
        validate_report(s, r, price_evidence_ids=[REF])


def test_recheck_bypassed_model(data, node):
    bad = data.evidence[0].model_copy(update={"payload_json": "{}"})
    forged = data.model_copy(update={"evidence": (bad,)})
    with pytest.raises(ValidationError, match="hash mismatch"):
        validate_output(node, forged)
    with pytest.raises(ValidationError, match="hash mismatch"):
        ReportBuilder(forged)
