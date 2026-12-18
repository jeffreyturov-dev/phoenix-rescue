"""Exercise Phoenix Rescue through an official MCP SDK client."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import anyio
from mcp import ClientSession, StdioServerParameters, stdio_client
from mcp.shared.exceptions import MCPError

from phoenix_rescue.proxy import MCP_META_KEY

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = PROJECT_ROOT / "examples" / "broken_server.py"


async def run_demo() -> dict[str, Any]:
    parameters = StdioServerParameters(
        command=sys.executable,
        args=[
            "-m",
            "phoenix_rescue",
            "wrap",
            "--",
            sys.executable,
            str(SERVER_PATH),
        ],
        cwd=PROJECT_ROOT,
    )
    async with stdio_client(parameters) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            tools = await session.list_tools()
            tool_names = {tool.name for tool in tools.tools}
            assert {"echo", "create_note", "legacy_schema_failure"} <= tool_names

            success = await session.call_tool("echo", {"text": "synthetic-ok"})
            assert not success.is_error
            assert success.meta is None
            assert success.content[0].type == "text"
            assert success.content[0].text == "synthetic-ok"

            schema_failure = await session.call_tool("legacy_schema_failure", {})
            assert schema_failure.is_error
            assert schema_failure.meta is not None
            schema_advice = schema_failure.meta[MCP_META_KEY]
            assert schema_advice["runbook_id"] == "schema-unknown-field"

            unmatched = await session.call_tool("unmatched_failure", {})
            assert unmatched.is_error
            assert unmatched.meta is not None
            unmatched_advice = unmatched.meta[MCP_META_KEY]
            assert unmatched_advice["matched"] is False

            credential_failure = await session.call_tool("credential_failure", {})
            serialized = json.dumps(
                credential_failure.model_dump(by_alias=True), ensure_ascii=False
            )
            assert "SYNTHETIC_INVALID_VALUE_123456" not in serialized
            assert "[REDACTED]" in serialized

            unknown_tool = await session.call_tool("missing_synthetic_tool", {})
            assert unknown_tool.is_error
            assert unknown_tool.meta is not None
            unknown_tool_id = unknown_tool.meta[MCP_META_KEY]["runbook_id"]
            assert unknown_tool_id == "mcp-unknown-tool"

            protocol_runbook = None
            try:
                await session.call_tool("protocol_failure", {})
            except MCPError as exc:
                data = exc.error.data
                assert isinstance(data, dict)
                protocol_runbook = data["phoenix_rescue"]["runbook_id"]
            assert protocol_runbook == "schema-missing-required"

            return {
                "status": "PASS",
                "sdk": "mcp 2.x",
                "tools_discovered": len(tools.tools),
                "success_passthrough": True,
                "schema_runbook": schema_advice["runbook_id"],
                "unmatched_is_honest": unmatched_advice["matched"] is False,
                "unknown_tool_runbook": unknown_tool_id,
                "protocol_error_runbook": protocol_runbook,
                "synthetic_secret_redacted": True,
            }


def main() -> None:
    result = anyio.run(run_demo)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
