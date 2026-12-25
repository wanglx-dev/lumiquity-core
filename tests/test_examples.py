"""Exercise the documented examples from outside the source directory."""

import runpy
import sys
from pathlib import Path

import pytest

from lumiquity_core import ReportV1, validate_report
from lumiquity_core.testing.demo import synthetic_snapshot

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.fixture(autouse=True)
def isolated_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["example"])


def test_check_evidence(capsys: pytest.CaptureFixture[str]) -> None:
    runpy.run_path(str(EXAMPLES / "check_evidence.py"), run_name="__main__")
    result = capsys.readouterr()
    assert result.out.splitlines() == [
        "Sales of USD 840.00 match the snapshot and cite 1 source.",
        "Missing citation rejected for sales (AGENT_UNSUPPORTED_CLAIM).",
        "Price source rejected for sales (AGENT_UNKNOWN_REFERENCE).",
        "Edited sales figure rejected (REPORT_NUMERIC_MISMATCH).",
    ]
    assert not result.err


def test_offline_research(capsys: pytest.CaptureFixture[str]) -> None:
    runpy.run_path(str(EXAMPLES / "offline_research.py"), run_name="__main__")
    result = capsys.readouterr()
    report = validate_report(synthetic_snapshot(), ReportV1.model_validate_json(result.out))
    assert result.err.strip() == "FakeGateway calls: 2"
    assert report.is_example
    assert report.assessment.stance == "insufficient"
    assert report.missing_data == ["prior period"]
    assert len(report.citations) == 2


def test_readme_claim_trace() -> None:
    import asyncio

    from lumiquity_core import validate_output
    from lumiquity_core.testing.demo import run_demo

    snapshot = synthetic_snapshot()
    report, _ = asyncio.run(run_demo())
    checked = validate_report(snapshot, ReportV1.model_validate_json(report.model_dump_json()))
    sales = next(m for m in snapshot.metrics if m.name == "sales")
    node = validate_output(
        checked.sections.fundamentals,
        snapshot,
        allowed_evidence_ids=set(sales.input_refs),
    )
    claim = node.claims[0]
    citation = next(c for c in checked.citations if c.evidence_id in claim.evidence_ids)
    assert claim.claim_id in citation.locations
    assert claim.claim_id == "sales:item"
    assert str(citation.source_url) == "https://example.org/fixtures/2"


def test_reference_scope_is_explicit() -> None:
    from lumiquity_core import EvidenceError, validate_output
    from lumiquity_core.testing.demo import observation

    snapshot = synthetic_snapshot()
    node = observation(snapshot, 0, "sales", "A sales observation.")
    # Membership in a snapshot alone cannot determine relevance to a claim.
    assert validate_output(node, snapshot) == node
    sales = next(m for m in snapshot.metrics if m.name == "sales")
    with pytest.raises(EvidenceError, match="AGENT_UNKNOWN_REFERENCE"):
        validate_output(node, snapshot, allowed_evidence_ids=set(sales.input_refs))


def test_edited_number_is_structurally_valid() -> None:
    import asyncio
    import json

    from lumiquity_core import ReportValidationError
    from lumiquity_core.testing.demo import run_demo

    report, _ = asyncio.run(run_demo())
    wire = json.loads(report.model_dump_json())
    wire["sections"]["fundamentals"]["numbers"][0]["value"] = "8400.00"
    parsed = ReportV1.model_validate(wire)
    with pytest.raises(ReportValidationError, match="REPORT_NUMERIC_MISMATCH"):
        validate_report(synthetic_snapshot(), parsed)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"assessment": {"stance": "watch"}}, "Missing core evidence"),
        ({"trade_plan": {"entry_conditions": ["example"]}}, "Unavailable plans"),
        ({"trade_plan": {"status": "available"}}, "Insufficient evidence"),
    ],
)
def test_demo_rejects_unsupported_actions(change, message) -> None:
    import asyncio

    from pydantic import ValidationError

    from lumiquity_core.testing.demo import run_demo

    report, _ = asyncio.run(run_demo())
    wire = report.model_dump(mode="json")
    for field, edits in change.items():
        wire[field].update(edits)
    with pytest.raises(ValidationError, match=message):
        ReportV1.model_validate(wire)
