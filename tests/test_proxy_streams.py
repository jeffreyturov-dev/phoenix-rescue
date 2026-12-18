from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from phoenix_rescue.catalog import Catalog
from phoenix_rescue.proxy import (
    MCP_META_KEY,
    PendingCall,
    StdioProxy,
    _error_response,
    _jsonrpc_error_text,
    _request_key,
    _result_error_text,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = PROJECT_ROOT / "examples" / "broken_server.py"


class MemoryWriter:
    def __init__(self) -> None:
        self.payload = bytearray()
        self.closed = False

    def write(self, data: bytes) -> None:
        self.payload.extend(data)

    async def drain(self) -> None:
        return None

    def close(self) -> None:
        self.closed = True

    async def wait_closed(self) -> None:
        return None

    def messages(self) -> list[dict[str, Any]]:
        return [json.loads(line) for line in bytes(self.payload).splitlines()]


def test_run_starts_real_server_and_shuts_down_cleanly(
    catalog: Catalog, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def exercise() -> int:
        reader = asyncio.StreamReader()
        reader.feed_eof()
        writer = MemoryWriter()

        async def fake_open_stdio() -> tuple[asyncio.StreamReader, MemoryWriter]:
            return reader, writer

        monkeypatch.setattr("phoenix_rescue.proxy._open_client_stdio", fake_open_stdio)
        proxy = StdioProxy((sys.executable, str(SERVER_PATH)), catalog)
        return await asyncio.wait_for(proxy.run(), timeout=10)

    assert asyncio.run(exercise()) == 0


def test_client_pump_tracks_calls_and_rejects_invalid_json(catalog: Catalog) -> None:
    async def exercise() -> tuple[StdioProxy, MemoryWriter, MemoryWriter]:
        proxy = StdioProxy(("synthetic",), catalog)
        client_output = MemoryWriter()
        upstream_input = MemoryWriter()
        proxy.client_writer = client_output  # type: ignore[assignment]
        reader = asyncio.StreamReader()
        reader.feed_data(b"not-json\n")
        reader.feed_data(
            b'{"jsonrpc":"2.0","id":9,"method":"tools/call",'
            b'"params":{"name":"echo","arguments":{}}}\n'
        )
        reader.feed_data(b'{"jsonrpc":"2.0","method":"notifications/initialized"}')
        reader.feed_eof()
        await proxy._pump_client(reader, upstream_input)  # type: ignore[arg-type]
        return proxy, client_output, upstream_input

    proxy, client_output, upstream_input = asyncio.run(exercise())
    assert proxy.pending["9"].tool == "echo"
    assert client_output.messages()[0]["error"]["code"] == -32700
    assert len(upstream_input.payload.splitlines()) == 2


def test_upstream_pump_enriches_error_and_forwards_success(catalog: Catalog) -> None:
    async def exercise() -> MemoryWriter:
        proxy = StdioProxy(("synthetic",), catalog)
        output = MemoryWriter()
        proxy.client_writer = output  # type: ignore[assignment]
        proxy.pending["1"] = PendingCall(request_id=1, tool="legacy_schema_failure")
        reader = asyncio.StreamReader()
        reader.feed_data(b'{"jsonrpc":"2.0","id":0,"result":{"content":[]}}\n')
        reader.feed_data(
            b'{"jsonrpc":"2.0","id":1,"result":{"isError":true,'
            b'"content":[{"type":"text","text":"Additional property is not allowed"}]}}\n'
        )
        reader.feed_eof()
        await proxy._pump_upstream(reader)
        return output

    messages = asyncio.run(exercise()).messages()
    assert messages[0]["result"] == {"content": []}
    assert messages[1]["result"]["_meta"][MCP_META_KEY]["runbook_id"] == ("schema-unknown-field")


def test_upstream_pump_rejects_invalid_json(catalog: Catalog) -> None:
    async def exercise() -> None:
        proxy = StdioProxy(("synthetic",), catalog)
        reader = asyncio.StreamReader()
        reader.feed_data(b"not-json\n")
        reader.feed_eof()
        with pytest.raises(RuntimeError, match="invalid JSON"):
            await proxy._pump_upstream(reader)

    asyncio.run(exercise())


def test_pending_calls_receive_error_when_upstream_closes(catalog: Catalog) -> None:
    async def exercise() -> MemoryWriter:
        proxy = StdioProxy(("synthetic",), catalog)
        output = MemoryWriter()
        proxy.client_writer = output  # type: ignore[assignment]
        proxy.pending["1"] = PendingCall(request_id=1, tool="echo")
        await proxy._fail_pending("Synthetic upstream closed")
        return output

    response = asyncio.run(exercise()).messages()[0]
    assert response["id"] == 1
    assert response["error"]["message"] == "Synthetic upstream closed"
    assert response["error"]["data"]["tool"] == "echo"


def test_error_extraction_and_response_helpers() -> None:
    assert (
        _result_error_text(
            {"content": [{"type": "text", "text": "first"}, {"type": "text", "text": "second"}]}
        )
        == "first\nsecond"
    )
    assert json.loads(_result_error_text({"structuredContent": {"error": "synthetic"}})) == {
        "structuredContent": {"error": "synthetic"}
    }
    assert "Invalid request" in _jsonrpc_error_text(
        {"message": "Invalid request", "data": {"field": "title"}}
    )
    assert "nested" in _jsonrpc_error_text({"message": {"nested": "value"}})
    assert _request_key("abc") == '"abc"'
    assert _request_key(4) == "4"
    assert _error_response(1, -1, "failure")["error"]["code"] == -1
    assert _error_response(1, -1, "failure", tool="echo")["error"]["data"] == {"tool": "echo"}
