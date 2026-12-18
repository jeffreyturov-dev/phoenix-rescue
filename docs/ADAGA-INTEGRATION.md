# Using Phoenix Rescue in the Adaga Solutions ecosystem

This document describes integration options. It does not mean that a production deployment has already occurred.

## 1. Internal dogfooding with stdio MCP servers

Phoenix Rescue can wrap an internal MCP stdio server without changing that server's code:

```bash
phoenix-rescue wrap -- /absolute/path/to/python /absolute/path/to/server.py
```

The MCP client launches this command instead of the original server. Start with a synthetic or non-mutating development server, then run:

```bash
phoenix-rescue runbooks test
uv run python examples/demo_client.py
uv run python examples/strict_dlp_client.py
```

Recommended rollout:

1. Replay the bundled fixtures and the real SDK demonstrations.
2. Wrap one development server and exercise its normal success and failure paths.
3. Review every custom runbook as operational configuration; never include customer credentials or private infrastructure details.
4. Use default `redact` mode when the agent needs ordinary result payloads.
5. Use `strict` mode only in a quarantined diagnostic workflow where suppressed payloads and `isError: true` are acceptable.
6. Verify external state after failures. Phoenix Rescue does not know whether a mutation committed.

For internal telemetry, count runbook IDs and outcome categories rather than collecting raw errors, arguments, or result payloads.

## 2. What changes for Adaga's public HTTP MCP facade

Phoenix Rescue 0.1 wraps stdio only. It cannot be placed directly in front of an HTTP Streamable MCP endpoint merely by changing a URL.

The safe options are:

- publish the open-source CLI and link it from Adaga Solutions;
- use it around local stdio adapters in a controlled internal environment;
- design a separate HTTP sidecar later, with explicit authentication, tenant isolation, body-size limits, streaming semantics, rate limits, and DLP scope.

Do not describe the current CLI as an HTTP gateway or as already deployed on the public Adaga facade.

## 3. Public presentation on adagasolutions.lu

A public project page can present Phoenix Rescue as an open-source developer tool with:

- the GitHub repository and release links;
- the problem it addresses and the runbook model;
- copy-paste installation and fixture commands;
- the real SDK demo output;
- the distinction between heuristic redaction and strict suppression;
- a visible link to `docs/DLP.md` and the remaining limitations;
- no claims of self-healing, guaranteed recovery, production adoption, or universal DLP.

Suggested page path: `/projets/phoenix-rescue/`. A site update should follow the normal Adaga source-generation, validation, mobile-browser, and verified deployment workflow rather than editing generated production HTML directly.

## 4. Product and community value

For Adaga Solutions, the reusable asset is the method:

- deterministic runbooks instead of invented diagnoses;
- positive and negative fixtures for every matcher;
- conservative stop conditions for unknown failures;
- no automatic mutation or blind retry;
- an explicit, tested security boundary.

Potential public contributions include new vendor-neutral failure fixtures, SDK compatibility reports, and reviewed runbooks. Real customer errors must be converted into minimal synthetic reproductions before publication.
