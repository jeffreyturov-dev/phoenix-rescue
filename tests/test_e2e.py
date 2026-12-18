from __future__ import annotations

import anyio

from examples.demo_client import run_demo
from examples.strict_dlp_client import run_strict_demo


def test_official_mcp_sdk_end_to_end() -> None:
    result = anyio.run(run_demo)
    assert result["status"] == "PASS"
    assert result["tools_discovered"] == 8
    assert result["success_passthrough"] is True
    assert result["schema_runbook"] == "schema-unknown-field"
    assert result["unknown_tool_runbook"] == "mcp-unknown-tool"
    assert result["protocol_error_runbook"] == "schema-missing-required"
    assert result["unmatched_is_honest"] is True
    assert result["synthetic_secret_redacted"] is True


def test_official_mcp_sdk_strict_dlp_end_to_end() -> None:
    result = anyio.run(run_strict_demo)
    assert result["status"] == "PASS"
    assert result["mode"] == "strict"
    assert result["tools_discovered"] == 8
    assert result["success_suppressed"] is True
    assert result["structured_success_suppressed"] is True
    assert result["error_suppressed"] is True
    assert result["stderr_suppressed"] is True
    assert result["opaque_canary_absent"] is True
