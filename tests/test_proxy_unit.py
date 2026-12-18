from __future__ import annotations

import asyncio

import pytest

from phoenix_rescue.catalog import Catalog
from phoenix_rescue.diagnosis import DiagnosisEngine
from phoenix_rescue.proxy import (
    MCP_META_KEY,
    StdioProxy,
    _enrich_jsonrpc_error,
    _enrich_result,
)


def test_result_enrichment_preserves_existing_metadata(catalog: Catalog) -> None:
    advice = DiagnosisEngine(catalog).diagnose(
        "create_note", "Additional property 'legacy_body' is not allowed"
    )
    message = {
        "jsonrpc": "2.0",
        "id": 1,
        "result": {
            "content": [{"type": "text", "text": "Additional property is not allowed"}],
            "isError": True,
            "_meta": {"upstream": {"request": "synthetic"}},
        },
    }
    enriched = _enrich_result(message, advice)
    assert enriched["result"]["_meta"]["upstream"]["request"] == "synthetic"
    assert enriched["result"]["_meta"][MCP_META_KEY]["runbook_id"] == "schema-unknown-field"
    assert len(enriched["result"]["content"]) == 2


def test_result_enrichment_redacts_original_error(catalog: Catalog) -> None:
    advice = DiagnosisEngine(catalog).diagnose("list_notes", "HTTP 401 authentication failed")
    message = {
        "jsonrpc": "2.0",
        "id": "request-1",
        "result": {
            "content": [
                {
                    "type": "text",
                    "text": "HTTP 401 api_key=SYNTHETIC_INVALID_VALUE_123456",
                }
            ],
            "isError": True,
        },
    }
    enriched = _enrich_result(message, advice)
    serialized = str(enriched)
    assert "SYNTHETIC_INVALID_VALUE_123456" not in serialized
    assert enriched["result"]["content"][0]["text"].endswith("api_key=[REDACTED]")


def test_jsonrpc_error_enrichment_preserves_error_code(catalog: Catalog) -> None:
    advice = DiagnosisEngine(catalog).diagnose("create_note", "Missing required property title")
    message = {
        "jsonrpc": "2.0",
        "id": 7,
        "error": {"code": -32602, "message": "Missing required property title"},
    }
    enriched = _enrich_jsonrpc_error(message, advice)
    assert enriched["error"]["code"] == -32602
    assert enriched["error"]["data"]["phoenix_rescue"]["runbook_id"] == "schema-missing-required"


def test_pending_calls_track_tool_name_and_remove_after_response(catalog: Catalog) -> None:
    proxy = StdioProxy(("synthetic-upstream",), catalog)
    proxy._track_tool_call(
        {
            "jsonrpc": "2.0",
            "id": 42,
            "method": "tools/call",
            "params": {"name": "echo", "arguments": {"private": "not-stored"}},
        }
    )
    assert proxy.pending["42"].tool == "echo"
    success = {"jsonrpc": "2.0", "id": 42, "result": {"content": [], "isError": False}}
    assert proxy._enrich_if_tool_error(success) is success
    assert not proxy.pending


def test_upstream_stderr_is_redacted(capsys: pytest.CaptureFixture[str], catalog: Catalog) -> None:
    async def exercise() -> None:
        proxy = StdioProxy(("synthetic-upstream",), catalog)
        reader = asyncio.StreamReader()
        reader.feed_data(b"api_key=SYNTHETIC_INVALID_VALUE_123456\n")  # pragma: allowlist secret
        reader.feed_eof()
        await proxy._pump_stderr(reader)

    asyncio.run(exercise())
    captured = capsys.readouterr()
    assert "SYNTHETIC_INVALID_VALUE_123456" not in captured.err
    assert "api_key=[REDACTED]" in captured.err
