"""Synthetic MCP server used by the demo and end-to-end tests."""

from __future__ import annotations

import sys
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.shared.exceptions import MCPError

server = MCPServer("phoenix-rescue-synthetic-upstream", version="0.1.0")


@server.tool(name="echo", structured_output=False)
def echo(text: str) -> str:
    """Return synthetic text without changing any state."""
    return text


@server.tool(name="create_note", structured_output=False)
def create_note(title: str, body: str) -> str:
    """Pretend to create a note in memory; no data is persisted."""
    return f"note-created:{title}:{len(body)}"


@server.tool(name="legacy_schema_failure", structured_output=False)
def legacy_schema_failure() -> str:
    """Simulate a client sending a removed argument to a new server schema."""
    raise ToolError("Additional property 'legacy_body' is not allowed")


@server.tool(name="unmatched_failure", structured_output=False)
def unmatched_failure() -> str:
    """Simulate an undocumented failure that must not receive a fabricated diagnosis."""
    raise ToolError("Synthetic upstream returned an undocumented failure")


@server.tool(name="protocol_failure", structured_output=False)
def protocol_failure() -> str:
    """Simulate a JSON-RPC tool-call error rather than an isError result."""
    raise MCPError(code=-32602, message="Missing required property 'title'")


@server.tool(name="credential_failure", structured_output=False)
def credential_failure() -> str:
    """Simulate an authentication error containing an invalid synthetic credential."""
    print(
        "upstream api_key=SYNTHETIC_INVALID_VALUE_123456",
        file=sys.stderr,
        flush=True,
    )
    raise ToolError("HTTP 401 authentication failed; api_key=SYNTHETIC_INVALID_VALUE_123456")


@server.tool(name="sensitive_failure", structured_output=False)
def sensitive_failure(text: str) -> str:
    """Simulate an undocumented failure containing an arbitrary opaque value."""
    print(f"upstream opaque value: {text}", file=sys.stderr, flush=True)
    raise ToolError(f"Undocumented synthetic failure containing opaque value: {text}")


@server.tool(name="structured_sensitive")
def structured_sensitive(text: str) -> dict[str, Any]:
    """Return an arbitrary value in both structured and textual MCP content."""
    return {"opaque": text, "nested": {"value": text}}


if __name__ == "__main__":
    server.run(transport="stdio")
