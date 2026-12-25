# Reading a V1 research report

A schema-valid report can still disagree with its source. Parse the report,
then call `validate_report` with the original, independently trusted snapshot.
Keep the snapshot and the caller's source policy together.

| Fields | Interpretation |
| --- | --- |
| `id`, `schema_version`, `is_example`, `research_scope` | Identify the report, format, fixture status and caller-defined scope. |
| `security`, `snapshot` | Security identity, cutoff, price type and time, price metric ID and financial periods. |
| `sections` | Fundamentals, valuation, news, sentiment and market nodes. Each carries a status, summary, claims, risks, missing inputs, assumptions, contradictions and numbers. |
| `citations` | Evidence and snapshot IDs, publisher, URL, publication and availability times, digest, locations and up to three headline figures. |
| `assessment`, `missing_data`, `risk_checks` | Caller-supplied assessment and context. Stances are watch, wait, avoid and insufficient. |
| `debate`, `trade_plan` | Opposing claims, unresolved questions and optional actionable content in a required plan object. The builder can supply an unavailable plan. |

## Where checks apply

1. [Snapshot](src/lumiquity_core/models/data.py) checks include evidence
   digests, cutoff times, duplicate IDs, supported securities and metric inputs.
   The caller supplies calculations. A hash does not establish authorship.
2. [Node validation](src/lumiquity_core/evidence/__init__.py) checks references.
   Scope direct citations with `allowed_evidence_ids`. Inspect metric inputs
   separately when applying a source policy.
3. [Report V1](src/lumiquity_core/models/report.py) checks links in both
   directions. A citation location must point to a claim or metric that
   references it. An available amount requires evidence. A missing amount
   needs a reason. A scenario needs assumptions.
4. [Reconciliation](src/lumiquity_core/reports/builder.py) compares the
   report to its snapshot. Editing a decimal can pass step 3 and fail here.
   Try [the example](examples/check_evidence.py).

## Conservative defaults

A missing price, no financial periods, incomplete fundamentals or insufficient
evidence quality requires an insufficient stance. Meeting those prerequisites
does not select a stance. An insufficient assessment cannot carry an available
trade plan. Available plans require entry and exit conditions, invalidation
criteria and assumptions. Unavailable plans must clear actionable conditions.

The library supplies no trading signals or decision thresholds. Treat all free
text as untrusted. Remove private information before sharing even a report that
passes every check. See the [report schema](schemas/ReportV1.schema.json),
[snapshot schema](schemas/DataSnapshot.schema.json) and [security guidance](SECURITY.md).
