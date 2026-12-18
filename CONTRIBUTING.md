# Contributing

Keep the MVP deterministic, local, and honest about its evidence.

## Run the checks

```bash
uv sync
uv run pytest --cov=phoenix_rescue --cov-report=term-missing
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv build
```

## Add a runbook

1. Add a data-only entry to `src/phoenix_rescue/data/runbooks.json`.
2. Add at least one positive and one negative fixture to `src/phoenix_rescue/data/fixtures.json`.
3. Use synthetic errors only; never paste live credentials or private customer logs.
4. Include verification and stop conditions. Set `retry_safe` conservatively.
5. Add tests for ambiguity with related runbooks.
6. Run the complete check suite.

A fixture proves matcher behavior, not real-world recovery effectiveness. Document live validation separately and never replace that distinction with marketing language.

## Safety invariants

Changes that introduce automatic retries, command execution, network transmission, or logging of tool arguments require an explicit design change and security review. They are outside the 0.1 contract.
