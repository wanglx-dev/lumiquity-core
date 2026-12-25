# Changelog

## Unreleased

## 0.1.0

- Added CI on Linux for Python 3.12, 3.13 and 3.14. Each job installs the
  built wheel, runs the test suite and compares fresh and replayed reports.
- Added archive checks for unexpected files, missing license texts and
  differences between source and packaged modules.
- This release keeps the V1 report and snapshot formats from 0.1.0.dev4.
  No runtime behavior changes are intended.

## Earlier development snapshots

### 0.1.0.dev4

- Documented the V1 report contract and source selection rules.
- Removed an unused indicator-specific convenience property from the snapshot
  model. Read the snapshot adjustment and metric inputs directly. JSON formats
  are unchanged.

### 0.1.0.dev3

- Added an offline example that rejects a missing citation, an out-of-scope
  citation and an edited sales figure. Added tests for both example scripts
  and the difference between structural validity and snapshot consistency.
- Documented source selection, replay behavior, private reporting and
  contribution checks. Added Apache-2.0 metadata and a dependency inventory.
- Kept the runtime modules and both JSON Schemas unchanged from 0.1.0.dev2.

### 0.1.0.dev2

- Added asynchronous workflow execution with checkpoint reuse, a fake
  gateway and a deterministic report example.

### 0.1.0.dev1

- Added evidence reference checks and snapshot-based report construction.

### 0.1.0.dev0

- Introduced snapshot and report models, JSON Schemas and provider protocols.
