from __future__ import annotations

import asyncio
import json
import random
from typing import Any

import pytest

from phoenix_rescue.catalog import Catalog
from phoenix_rescue.cli import build_parser
from phoenix_rescue.proxy import (
    DLP_META_KEY,
    MCP_META_KEY,
    STRICT_RESULT_NOTICE,
    STRICT_STDERR_NOTICE,
    PendingCall,
    StdioProxy,
)


def _track(proxy: StdioProxy, request_id: Any = "client-request") -> None:
    if isinstance(request_id, str):
        key = json.dumps(request_id, separators=(",", ":"))
    else:
        key = str(request_id)
    proxy.pending[key] = PendingCall(request_id=request_id, tool="synthetic_tool")


def _serialized(message: dict[str, Any]) -> str:
    return json.dumps(message, ensure_ascii=False, sort_keys=True)


def test_strict_success_drops_all_upstream_result_fields(catalog: Catalog) -> None:
    proxy = StdioProxy(("synthetic",), catalog, dlp_mode="strict")
    _track(proxy)
    canary = "opaque-value-without-a-known-secret-shape-Ω"
    message = {
        "jsonrpc": "2.0",
        "id": "client-request",
        "result": {
            "content": [
                {"type": "text", "text": canary},
                {"type": "image", "data": canary, "mimeType": "image/png"},
            ],
            "structuredContent": {"nested": [canary]},
            "_meta": {"upstream": canary},
            "unknownFutureField": canary,
            "isError": False,
        },
        "unknownTopLevelField": canary,
    }

    safe = proxy._enrich_if_tool_error(message)
    serialized = _serialized(safe)

    assert canary not in serialized
    assert safe["id"] == "client-request"
    assert set(safe) == {"jsonrpc", "id", "result"}
    assert set(safe["result"]) == {"content", "isError", "_meta"}
    assert safe["result"]["isError"] is True
    assert safe["result"]["content"] == [{"type": "text", "text": STRICT_RESULT_NOTICE}]
    assert safe["result"]["_meta"][DLP_META_KEY] == {
        "mode": "strict",
        "upstream_content": "suppressed",
        "upstream_result": "success",
    }


def test_strict_error_keeps_only_static_advice_and_protocol_fields(catalog: Catalog) -> None:
    proxy = StdioProxy(("synthetic",), catalog, dlp_mode="strict")
    _track(proxy, 42)
    canary = "completely-unclassified-private-value-秘密"
    message = {
        "jsonrpc": "2.0",
        "id": 42,
        "result": {
            "content": [{"type": "text", "text": f"Undocumented failure: {canary}"}],
            "structuredContent": {canary: canary},
            "_meta": {canary: [canary]},
            "isError": True,
        },
    }

    safe = proxy._enrich_if_tool_error(message)
    serialized = _serialized(safe)

    assert canary not in serialized
    assert safe["id"] == 42
    assert safe["result"]["isError"] is True
    assert safe["result"]["_meta"][MCP_META_KEY]["matched"] is False
    assert safe["result"]["_meta"][DLP_META_KEY]["mode"] == "strict"


def test_strict_jsonrpc_error_drops_message_data_and_non_numeric_code(catalog: Catalog) -> None:
    proxy = StdioProxy(("synthetic",), catalog, dlp_mode="strict")
    _track(proxy, "original-client-id")
    canary = "opaque-protocol-error-data"

    safe = proxy._enrich_if_tool_error(
        {
            "jsonrpc": "2.0",
            "id": "original-client-id",
            "error": {"code": canary, "message": canary, "data": {canary: canary}},
        }
    )

    assert canary not in _serialized(safe)
    assert safe["id"] == "original-client-id"
    assert safe["error"]["code"] == -32603
    assert canary not in safe["error"]["message"]
    assert set(safe["error"]["data"]) == {"phoenix_rescue", DLP_META_KEY}


def test_strict_malformed_tool_response_fails_closed(catalog: Catalog) -> None:
    proxy = StdioProxy(("synthetic",), catalog, dlp_mode="strict")
    _track(proxy)
    canary = "opaque-malformed-response"

    safe = proxy._enrich_if_tool_error(
        {"jsonrpc": "2.0", "id": "client-request", "unexpected": canary}
    )

    assert canary not in _serialized(safe)
    assert safe["error"]["code"] == -32603
    assert safe["error"]["data"][DLP_META_KEY]["upstream_content"] == "suppressed"


def test_strict_mode_scope_does_not_rewrite_untracked_messages(catalog: Catalog) -> None:
    proxy = StdioProxy(("synthetic",), catalog, dlp_mode="strict")
    discovery = {
        "jsonrpc": "2.0",
        "id": "not-a-tool-call",
        "result": {"tools": [{"name": "synthetic", "description": "discovery is out of scope"}]},
    }
    assert proxy._enrich_if_tool_error(discovery) is discovery


def test_strict_stderr_never_echoes_arbitrary_upstream_text(
    capsys: pytest.CaptureFixture[str], catalog: Catalog
) -> None:
    async def exercise() -> None:
        proxy = StdioProxy(("synthetic",), catalog, dlp_mode="strict")
        reader = asyncio.StreamReader()
        reader.feed_data("opaque-stderr-Ω\n".encode())
        reader.feed_data(b"\xff\xfe invalid utf-8 remains suppressed\n")
        reader.feed_data(b"\n")
        reader.feed_eof()
        await proxy._pump_stderr(reader)

    asyncio.run(exercise())
    captured = capsys.readouterr()
    assert "opaque-stderr" not in captured.err
    assert "invalid utf-8" not in captured.err
    assert captured.err.splitlines() == [STRICT_STDERR_NOTICE, STRICT_STDERR_NOTICE]


def _opaque_tree(rng: random.Random, canary: str, depth: int = 0) -> Any:
    alphabet = "abcXYZ019 éΩ秘密!@#$%^&*"
    text = canary + "".join(rng.choice(alphabet) for _ in range(rng.randrange(30)))
    if depth >= 3:
        return rng.choice([text, rng.randrange(1000), True, False, None])
    choice = rng.randrange(6)
    if choice == 0:
        return text
    if choice == 1:
        return [_opaque_tree(rng, canary, depth + 1) for _ in range(rng.randrange(4))]
    if choice == 2:
        return {
            f"{canary}-key-{index}": _opaque_tree(rng, canary, depth + 1)
            for index in range(rng.randrange(4))
        }
    return rng.choice([text, rng.randrange(1000), True, False, None])


def test_strict_mode_deterministic_unicode_structure_fuzz(catalog: Catalog) -> None:
    rng = random.Random(20261218)  # noqa: S311 - deterministic non-cryptographic test data
    for index in range(250):
        canary = f"opaque-canary-{index}-Œ-秘密"
        proxy = StdioProxy(("synthetic",), catalog, dlp_mode="strict")
        _track(proxy, index)
        result = {
            "content": [{"type": "text", "text": f"failure {canary}"}],
            "structuredContent": _opaque_tree(rng, canary),
            "_meta": _opaque_tree(rng, canary),
            "unknown": _opaque_tree(rng, canary),
            "isError": index % 2 == 0,
        }
        safe = proxy._enrich_if_tool_error({"jsonrpc": "2.0", "id": index, "result": result})
        assert canary not in _serialized(safe)


def test_wrap_parser_exposes_strict_mode_and_rejects_unknown_modes() -> None:
    args = build_parser().parse_args(["wrap", "--dlp", "strict", "--", "server"])
    assert args.dlp == "strict"
    assert args.upstream == ["--", "server"]

    with pytest.raises(SystemExit):
        build_parser().parse_args(["wrap", "--dlp", "unknown", "--", "server"])
