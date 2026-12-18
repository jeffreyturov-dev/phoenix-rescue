# DLP modes and threat model

Phoenix Rescue offers two different outbound policies for `wrap`. Neither mode turns the proxy into a sandbox or a universal data-loss-prevention product.

## Default: `redact`

```bash
phoenix-rescue wrap --dlp redact -- /absolute/path/to/python /absolute/path/to/server.py
```

- Successful `tools/call` results pass through unchanged.
- Known credential shapes are redacted in tool errors, JSON-RPC errors, and upstream stderr.
- This mode preserves normal MCP result payloads.
- Pattern-based redaction cannot recognize every secret. It is defense in depth, not a complete DLP guarantee.

## Opt-in: `strict`

```bash
phoenix-rescue wrap --dlp strict -- /absolute/path/to/python /absolute/path/to/server.py
```

Strict mode does not try to recognize secrets. For every upstream response correlated to a tracked `tools/call` request, it constructs a new response from an allowlist instead of filtering the upstream object:

- upstream text, binary/resource content, structured content, metadata, unknown fields, and top-level extras are discarded;
- the response ID comes from the original client request, not from the upstream response;
- a successful upstream result is represented only by a static suppression notice and `upstream_result: "success"` metadata;
- an upstream tool error is represented only by static runbook guidance and `upstream_result: "error"` metadata;
- for a JSON-RPC error, only a numeric error code and static Phoenix Rescue data are retained;
- malformed correlated responses become a generic JSON-RPC error instead of passing through;
- every non-empty upstream stderr line is replaced by a fixed suppression notice.

Within this narrow boundary, arbitrary upstream strings do not need to match a secret pattern in order to be disclosed: the implementation does not copy them into the outbound response.

### Why suppressed results are marked as errors

Every strict-mode tool result has `isError: true`, including a result whose upstream metadata says `success`.

This is intentional. The official MCP Python client validates `structuredContent` when a tool declares an output schema. Returning a false success without the required payload causes a client-side validation error. Marking the suppressed response as an error is honest and fail-closed. Check `_meta["com.adagasolutions.phoenix/dlp"].upstream_result` to distinguish the upstream outcome.

An upstream transport success never proves that a business operation committed. Verify external state before any retry.

## What strict mode does not cover

Strict mode is not a guarantee against every possible data leak:

- Client-to-upstream requests and tool arguments are intentionally forwarded.
- `initialize`, `tools/list`, resource discovery, notifications, server-to-client requests, and messages not correlated to a pending tool call pass through unchanged.
- Tool names and custom runbook text are configuration input, not sanitized secrets stores.
- The upstream subprocess remains trusted local code. Phoenix Rescue does not sandbox its filesystem, network, memory, process behavior, or malicious non-correlated messages.
- Timing, line counts, process behavior, resource consumption, and other side channels are outside the guarantee.
- Shell history, crash dumps, upstream logs, client logs, and other applications are outside the proxy boundary.
- No pattern-based mode can prove recognition of all credentials, personal data, or proprietary information.

Use strict mode when suppressing tool payloads is acceptable, such as a quarantined diagnostic environment. Use default mode for ordinary MCP operation, with additional controls appropriate to the data.

## Executable evidence

The test suite includes:

- opaque canaries that intentionally match no credential pattern;
- nested objects, arrays, JSON keys, metadata, unknown fields, and malformed responses;
- 250 deterministic randomized Unicode structures;
- arbitrary and invalid-UTF-8 stderr input;
- the official MCP Python SDK against a real Phoenix Rescue subprocess;
- textual success, structured success, tool failure, and real subprocess stderr checks.

Run the proof:

```bash
uv run pytest tests/test_dlp_strict.py tests/test_e2e.py -q
uv run python examples/strict_dlp_client.py
```

These tests demonstrate the implemented boundary. They do not certify an entire MCP deployment or prove compatibility with every SDK and server.
