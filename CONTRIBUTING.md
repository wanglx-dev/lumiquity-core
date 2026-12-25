# Contributing to Lumiquity Core

A useful bug report starts with a small, fictional snapshot and an expected
result. For example, show which number changed, which evidence ID it should
reference and which validation error you expected. Include the Python version,
Pydantic version and a command that reproduces the issue. For security concerns
use [the private reporting instructions](SECURITY.md).

## Local checks

Use Python 3.12–3.14 and uv from the root of a source checkout. The initial
sync needs an index or populated cache.

```sh
uv sync --locked
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy src
uv run --locked python examples/check_evidence.py
uv build
```

The test suite uses an installed package, including subprocess tests in
isolated mode. Run a focused test with
`uv run --locked pytest -q tests/test_examples.py`. When changing compatibility,
repeat the suite in a fresh environment for each affected Python version.

When adding a file for distribution, update the explicit source archive list in
`pyproject.toml`. Add runtime files to the wheel list too. Inspect both archives
before proposing a release. Keep local working files outside the package.

## Reproduce CI

CI uses uv 0.11.25 with the committed lockfile. In a clean checkout on Linux
or macOS, choose one supported Python version and run the following commands.
Use a disposable environment because this replaces the editable install.

```sh
uv sync --locked --python 3.12 --no-install-project
uv build --offline --no-build-isolation --python .venv/bin/python
.venv/bin/python -I .github/check_archives.py
uv pip install --python .venv/bin/python --offline --no-deps dist/*.whl
.venv/bin/python -I -m pytest -q
```

Start with an empty `dist/` directory. The archive check expects exactly one
source distribution and one wheel. Restore editable mode with `uv sync --locked`.

## What makes a useful patch

- Keep a change focused on one behavior. Start with a failing synthetic test.
  Include one accepted input and one minimally changed input that should fail.
- For evidence changes, cover direct citations and upstream metric inputs.
  For workflow changes, consider cancellation, cache reuse and stale inputs.
- Check compatibility with existing snapshot and report JSON. If a model
  changes, explain the migration and update the matching schema in `schemas/`.
  Run `tests/test_models.py` to compare both schemas with generated models.
- Adapters should work with caller-owned transports. Keep network access,
  provider SDKs, private prompts and live credentials out of the default tests.
- Add a brief explanation of the intended behavior, trade-offs and checks run
  to the pull request. Identify generated files and the source of any new
  dependency, code or fixture. Keep unrelated formatting changes separate.

## Data and rights

Use invented issuers, figures, fixed timestamps and example.org URLs. Avoid
uploading real prompts, filings, account details, access tokens, signed URLs,
or checkpoint files. Check diffs, fixtures, tracebacks and screenshots before
sharing. Include only work you have the right to contribute. Unless explicitly
stated otherwise, intentional contributions are offered under the project's
[Apache License 2.0](LICENSE). Keep upstream notices and update
[the dependency inventory](THIRD_PARTY.md) when dependencies change.
