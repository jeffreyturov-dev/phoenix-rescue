# Phoenix Rescue

Local-first, fixture-tested recovery guidance for Model Context Protocol (MCP) tool failures.

Phoenix Rescue wraps one MCP stdio server. In default `redact` mode, it redacts common credential shapes in errors and adds a relevant recovery runbook to the response already returned to the agent. Successful responses pass through unchanged. An opt-in `strict` DLP mode instead suppresses all upstream content from correlated tool responses and stderr.

It does **not** automatically retry, execute repairs, call a model, use a network service, or claim that an unknown error has been diagnosed.

> Status: local 0.1 MVP. Use synthetic failures first. This is not a transaction manager, a sandbox, or a universal data-loss-prevention boundary. Read `docs/DLP.md` before enabling strict mode.

## Why

An MCP error often reaches an agent without enough operational context. Phoenix Rescue adds:

- a deterministic diagnosis when a known matcher applies;
- ordered next steps and verification steps;
- explicit stop conditions;
- retry-safety guidance;
- fixture evidence for the matcher, not an unsupported promise that a fix works everywhere.

The catalog is data-only. It cannot encode shell commands or executable remediation.

## Requirements

- Python 3.11 or newer
- An MCP stdio server for proxy mode

The installed package has no runtime dependencies outside the Python standard library.

## Install from a source checkout

```bash
python -m pip install .
phoenix-rescue --version
```

For development, [uv](https://docs.astral.sh/uv/) installs the test and SDK dependencies:

```bash
uv sync
uv run pytest
```

## Replay the runbook fixtures

```bash
phoenix-rescue runbooks test
phoenix-rescue runbooks list
```

Every bundled runbook must have positive and negative fixtures. A passing fixture run verifies matching and the guidance contract; it does not prove recovery against a live external service.

## Diagnose one error

Avoid passing real credentials or private errors on a shell command line. Use a protected file or stdin:

```bash
printf '%s\n' "Additional property 'legacy_body' is not allowed" \
  | phoenix-rescue diagnose --tool create_note
```

Machine-readable output:

```bash
phoenix-rescue diagnose --tool create_note --json < protected-error.txt
```

If no runbook matches reliably, `matched` is `false` and Phoenix Rescue returns conservative stop-and-inspect guidance.

## Wrap an MCP stdio server

```bash
phoenix-rescue wrap -- /absolute/path/to/python /absolute/path/to/server.py
```

Configure your MCP client to launch that command instead of launching the upstream server directly. Keep upstream environment configuration in the client’s protected configuration. Phoenix Rescue inherits it for the child process but does not print it.

The proxy forwards initialization, discovery, notifications, server-to-client requests, and ordinary responses. It tracks only `tools/call` request IDs and tool names in memory. Tool arguments and successful results are not logged.

### What is added on failure

For MCP tool results with `isError: true`:

- common credential shapes are redacted in the error result;
- a text guidance block is appended;
- machine-readable advice is added under `_meta["com.adagasolutions.phoenix/rescue"]`.

For JSON-RPC errors associated with a tool call:

- common credential shapes are redacted;
- advice is added under `error.data.phoenix_rescue`.

No matching runbook produces explicit `matched: false` advice rather than a fabricated root cause.

### Strict DLP mode

```bash
phoenix-rescue wrap --dlp strict -- /absolute/path/to/python /absolute/path/to/server.py
```

For correlated `tools/call` responses, strict mode discards the complete upstream result or error payload and constructs a response from static safe fields. It covers text, structured content, metadata, unknown fields, and upstream stderr without relying on secret-pattern recognition.

Every suppressed tool result is marked `isError: true`, including an upstream success, so SDK output-schema validation cannot mistake a missing payload for a valid success. The DLP metadata records `upstream_result` as `success` or `error`.

This mode is intentionally not transparent: use it only when suppressing tool payloads is acceptable. Initialization, discovery, notifications, client-to-upstream arguments, non-correlated messages, side channels, and the upstream process itself are outside this boundary. See `docs/DLP.md` for the exact threat model and executable evidence.

## Run the synthetic demo

The demo server uses the official Python MCP SDK, which is a development dependency rather than a runtime dependency of Phoenix Rescue:

```bash
uv run python examples/demo_client.py
uv run python examples/strict_dlp_client.py
```

The default demo exercises a successful call, schema drift, an unknown tool, a JSON-RPC error, an unmatched failure, and redaction of synthetic credentials. The strict demo additionally proves suppression of an opaque canary in textual success, structured success, tool failure, and real subprocess stderr through the official SDK.

## Development checks

```bash
uv run pytest --cov=phoenix_rescue --cov-report=term-missing
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv build
```

The end-to-end suite connects an official MCP SDK client to Phoenix Rescue, which wraps a real synthetic MCP server subprocess.

## Security model

- No network access, telemetry, accounts, cloud storage, or model calls.
- No automatic retries or executable runbooks.
- No shell invocation for the upstream command.
- In default mode, common API keys, bearer tokens, JWTs, private keys, URL credentials, and named secrets are redacted in upstream errors and upstream stderr.
- Default redaction is heuristic and cannot recognize every secret or sensitive value.
- Optional strict mode suppresses all upstream content in correlated tool responses and stderr; its exact boundary and exclusions are documented in `docs/DLP.md`.
- Neither mode is universal DLP or a sandbox for the upstream subprocess.
- Phoenix Rescue does not determine whether a failed mutation committed upstream. Verify external state before any retry.
- Custom catalogs are local input. Review them like any other operational configuration.

See `SECURITY.md` for reporting guidance, `docs/DESIGN.md` for the MVP contract, `docs/DLP.md` for the DLP boundary, and `docs/ADAGA-INTEGRATION.md` for internal and public Adaga Solutions integration options.

## Current limits

- One upstream stdio server per proxy process.
- No HTTP transport, automatic server restart, saga ledger, automatic repair, or external-state proof.
- JSON-RPC batch messages are outside the MVP interception contract.
- Compatibility is tested with the bundled synthetic server and the pinned development SDK, not every MCP implementation.
- Strict DLP intentionally suppresses tool payloads and marks suppressed responses as errors; it is not ordinary transparent proxying.
- Public adoption and effectiveness on third-party production incidents remain unvalidated.

## License

MIT. See `LICENSE`.
