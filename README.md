# Lumiquity Core

[![CI](https://github.com/wanglx-dev/lumiquity-core/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/wanglx-dev/lumiquity-core/actions/workflows/ci.yml)

Check the numbers and citations in a financial research report against the
snapshot used to write it. Run the checks in a Python script, in a test, or at
each step of an asynchronous workflow.

**Python 3.12–3.14** · **Pydantic v2** · **Apache-2.0** · **0.1.0rc1 · Release candidate**

A sales figure changes from **$840.00** to **$8,400.00**. Both values parse as
decimals. Which one came from the disclosure? The example below catches the edit
and shows how to reject a citation that points to a price quote instead of the
disclosure.

[Quick start](#try-it-locally) · [Report contract](REPORT_CONTRACT.md) · [Workflow replay](#replay-a-research-workflow) · [Contributing](CONTRIBUTING.md)

| Change to the same synthetic report | How it is caught |
| --- | --- |
| Remove the supporting reference | A factual claim needs support |
| Cite the daily close for sales | The caller restricts eligible sales sources |
| Change USD 840 to USD 8,400 | Reconciliation finds a mismatch with the snapshot |

## Try it locally

Use a fresh virtual environment with Python 3.12, 3.13 or 3.14.
Start with a source checkout. If you already have one, skip the first two commands.

```sh
git clone https://github.com/wanglx-dev/lumiquity-core.git
cd lumiquity-core
python -m pip install .
python examples/check_evidence.py
```

Alternatively, use `uv sync --locked` and `uv run --locked python examples/check_evidence.py`.
Installation needs an index or a populated cache. Both examples run offline with
fictional records, no credentials, and no database.

```text
Sales of USD 840.00 match the snapshot and cite 1 source.
Missing citation rejected for sales (AGENT_UNSUPPORTED_CLAIM).
Price source rejected for sales (AGENT_UNKNOWN_REFERENCE).
Edited sales figure rejected (REPORT_NUMERIC_MISMATCH).
```

The [example](examples/check_evidence.py) supplies an explicit allowlist for
sales. Without that policy, a price quote is a valid reference to an item in the
snapshot. The library cannot infer whether a source supports arbitrary prose.

## Follow a claim to its source

The snapshot holds observations, a cutoff time, and metrics supplied by the
caller. Each metric points back to its inputs. Each report citation records where
the evidence was used. This example joins the three by ID.

```python
import asyncio

from lumiquity_core import validate_output, validate_report
from lumiquity_core.testing.demo import run_demo, synthetic_snapshot

snapshot = synthetic_snapshot()
report, _ = asyncio.run(run_demo())
checked = validate_report(snapshot, report)

sales = next(m for m in snapshot.metrics if m.name == "sales")
node = validate_output(
    checked.sections.fundamentals,
    snapshot,
    allowed_evidence_ids=set(sales.input_refs),
)
claim = node.claims[0]
citation = next(c for c in checked.citations if c.evidence_id in claim.evidence_ids)
assert claim.claim_id in citation.locations
print(claim.claim_id, citation.source_url)
```

The result is `sales:item https://example.org/fixtures/2`. That URL labels a
synthetic record. Neither the example nor the validator fetches it.

| When you need to… | Use | What it checks |
| --- | --- | --- |
| Load a snapshot | `DataSnapshot.model_validate_json` | Payload digests, availability at the cutoff, metric input IDs |
| Check an agent response | `validate_output` | Claim IDs, reference membership, available metrics and scenario assumptions |
| Assemble a report | `ReportBuilder.build` | Projects numbers, periods and citation locations from the snapshot |
| Recheck a received report | `ReportV1.model_validate_json`, then `validate_report` | Internal consistency, followed by reconciliation with the original snapshot |

Keep the trusted snapshot separately. A matching digest alone cannot establish
who published a record. Check source authenticity, calculation methods, data
rights and the meaning of each claim in your own application. For example,
`allowed_evidence_ids` restricts direct references. To restrict indirect inputs
too, inspect each metric's `input_refs` in a `policy` callback and raise
`EvidenceError` if necessary.

## Replay a research workflow

In [the demo](src/lumiquity_core/testing/demo.py), two agents independently
read a daily close and a sales disclosure through `FakeGateway`. A third node
combines their results. A single quarter cannot establish growth, so the
assessment stays `insufficient` and records the missing prior period.

```text
quote ──┐
        ├── summary ── assessment
sales ──┘
```

Use a new, private checkpoint directory. In a POSIX shell, run

```sh
python -m lumiquity_core.testing.demo --checkpoints .demo-cache > first.json
python -m lumiquity_core.testing.demo --checkpoints .demo-cache > second.json
cmp first.json second.json
```

Expect two fake gateway calls on the first run and zero on the second.
The counts go to standard error. The JSON files are identical. For a single
run without persistent storage, use `python examples/offline_research.py`.

### Connect your own components

1. Supply a `DataSnapshot`. The current model covers supported common stocks.
   Report V1 uses daily closes and takes price evidence from `OHLCV/raw` by
   default. Pass `price_evidence_ids` for other trusted inputs.
2. Implement an [Agent](src/lumiquity_core/agents/__init__.py) with a name,
   version and async `run(context)` method returning a `NodeOutput`. Call
   `Workflow.add_node` and `add_edge(parent, child)` to declare dependencies.
   A node receives copies of its direct parents' results. Use local claim IDs.
   The workflow prefixes them with the node name, including on replay.
3. Pass your [ModelGateway](src/lumiquity_core/providers/llm.py) to
   `Workflow.run`. The [provider protocols](src/lumiquity_core/providers/)
   also cover market data, filings, financial facts, news and snapshots.
   The optional [LangGraph adapter](src/lumiquity_core/workflows/langgraph.py)
   exposes a workflow as one async node. The host owns tracing and persistence.
4. Give `ReportBuilder` your snapshot. Supply section outputs, one section
   per metric and your own assessment. Use the same price inputs and optional
   headline figure callback when validating the result. Handle Pydantic
   `ValidationError` for invalid models and `EvidenceError` or
   `ReportValidationError` for failed checks.

The [snapshot](schemas/DataSnapshot.schema.json) and
[report](schemas/ReportV1.schema.json) JSON Schemas describe the wire format.
The Python validators also enforce relationships across fields and records.

## Privacy and failure behavior

- The bundled fake records stay local. Your own gateways and agents can perform
  I/O. Remove private query strings and credentials before building a snapshot.
  Source URLs and other metadata can appear in the report.
- A shared `LocalExecutor` reuses in-memory results. `FileCheckpointStore` saves
  plaintext outputs. Keep the directory private and separate by user. Checksums
  detect accidental changes. Only read files you trust.
- Change the agent version when its logic changes. The cache key includes the
  snapshot, parents, locale, agent and gateway configuration. An opaque gateway
  needs a stable, non-secret `cache_scope` to enable reuse. Never use an API key.
- Failed nodes can run again. Completed nodes, including `insufficient` results,
  can be reused. External effects may repeat after a crash. Coordinate concurrent
  writers separately and handle `CheckpointError` explicitly.

## Development and license

See the [changelog](CHANGELOG.md), [contribution guide](CONTRIBUTING.md) and [security policy](SECURITY.md) for project history, tests and
private reporting. Lumiquity Core is licensed under [Apache-2.0](LICENSE).
[Third-party packages](THIRD_PARTY.md) retain their own licenses. The examples
use synthetic data. This repository grants no rights to third-party research or
market data.
