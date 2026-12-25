"""Check a synthetic sales claim, its source, and the amount in the final report."""

import asyncio
from decimal import Decimal

from lumiquity_core import EvidenceError, ReportValidationError, validate_output, validate_report
from lumiquity_core.testing.demo import run_demo, synthetic_snapshot


def main() -> None:
    snapshot = synthetic_snapshot()
    report, _ = asyncio.run(run_demo())
    checked = validate_report(snapshot, report)

    # Restrict direct sales citations to the inputs of the trusted sales metric.
    sales = next(metric for metric in snapshot.metrics if metric.name == "sales")
    sources = set(sales.input_refs)
    section = checked.sections.fundamentals
    node = validate_output(section, snapshot, allowed_evidence_ids=sources)
    amount = section.numbers[0]
    count = len(node.claims[0].evidence_ids)
    print(f"Sales of {amount.currency} {amount.value} match the snapshot and cite {count} source.")

    # A price quote exists in the snapshot but cannot support this sales claim.
    price = checked.sections.market.numbers[0]
    for label, refs, expected in [
        ("Missing citation", [], "AGENT_UNSUPPORTED_CLAIM"),
        ("Price source", price.evidence_ids, "AGENT_UNKNOWN_REFERENCE"),
    ]:
        edited = node.model_copy(deep=True)
        edited.claims[0].evidence_ids = refs
        try:
            validate_output(edited, snapshot, allowed_evidence_ids=sources)
        except EvidenceError as error:
            if error.code != expected:
                raise
            print(f"{label} rejected for sales ({error.code}).")
        else:
            raise AssertionError(f"{label} unexpectedly accepted")

    # The edited amount still has the correct type. Reconcile it with the snapshot.
    amount.value = Decimal("8400.00")
    try:
        validate_report(snapshot, checked)
    except ReportValidationError as error:
        if error.code != "REPORT_NUMERIC_MISMATCH":
            raise
        print(f"Edited sales figure rejected ({error.code}).")
    else:
        raise AssertionError("Edited sales figure unexpectedly accepted")


if __name__ == "__main__":
    main()
