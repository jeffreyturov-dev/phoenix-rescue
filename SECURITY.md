# Security

Phoenix Rescue is designed to run locally without network access or telemetry. Its runbooks are data-only and the proxy never automatically executes a repair or retries a tool call.

## Reporting a vulnerability

Do not open a public issue containing credentials, customer data, private infrastructure details, or a reproducible secret leak. Until a public project security contact is configured, report vulnerabilities privately to the project operator through an already trusted channel.

Remove unnecessary secrets from reproduction material and use synthetic credentials whenever possible.

## Security boundaries

- Default error and stderr redaction covers common credential shapes, but it is not a complete DLP system.
- Optional strict mode constructs correlated tool responses without copying upstream content and suppresses upstream stderr. It does not cover discovery, notifications, client arguments, non-correlated messages, side channels, or malicious upstream process behavior.
- Strict mode marks every suppressed tool result as `isError: true`, including an upstream success. Consult the DLP metadata for the upstream outcome and verify external state before retrying.
- See `docs/DLP.md` for the precise boundary and its executable tests.
- A successful MCP transport response does not prove that a business operation succeeded.
- An upstream error does not prove that a mutation was not committed.
- Phoenix Rescue does not provide transactional rollback or external-state verification in version 0.1.
- Upstream servers remain trusted local subprocesses. The proxy does not sandbox them.

Run the synthetic examples before connecting Phoenix Rescue to a system with real side effects.
