"""Prove strict DLP through an official MCP SDK client and a real subprocess."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import anyio
from mcp import ClientSession, StdioServerParameters, stdio_client

from phoenix_rescue.proxy import (
    DLP_META_KEY,
    STRICT_RESULT_NOTICE,
    STRICT_STDERR_NOTICE,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SERVER_PATH = PROJECT_ROOT / "examples" / "broken_server.py"
OPAQUE_CANARY = "opaque-sdk-canary-without-a-secret-pattern-Ω-秘密"


def _dump(result: Any) -> str:
    return json.dumps(result.model_dump(by_alias=True), ensure_ascii=False, sort_keys=True)


async def run_strict_demo() -> dict[str, Any]:
    parameters = StdioServerParameters(
        command=sys.executable,
        args=[
            "-m",
            "phoenix_rescue",
            "wrap",
            "--dlp",
            "strict",
            "--",
            sys.executable,
            str(SERVER_PATH),
        ],
        cwd=PROJECT_ROOT,
    )
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8") as errlog:
        async with stdio_client(parameters, errlog=errlog) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools = await session.list_tools()

                success = await session.call_tool("echo", {"text": OPAQUE_CANARY})
                assert success.is_error
                assert success.meta is not None
                assert success.meta[DLP_META_KEY]["upstream_content"] == "suppressed"
                assert success.content[0].type == "text"
                assert success.content[0].text == STRICT_RESULT_NOTICE
                assert OPAQUE_CANARY not in _dump(success)

                structured = await session.call_tool(
                    "structured_sensitive", {"text": OPAQUE_CANARY}
                )
                assert structured.is_error
                assert structured.meta is not None
                assert structured.meta[DLP_META_KEY]["mode"] == "strict"
                assert OPAQUE_CANARY not in _dump(structured)
                assert "structuredContent" not in structured.model_dump(
                    by_alias=True, exclude_none=True
                )

                failure = await session.call_tool("sensitive_failure", {"text": OPAQUE_CANARY})
                assert failure.is_error
                assert failure.meta is not None
                assert failure.meta[DLP_META_KEY]["upstream_content"] == "suppressed"
                assert OPAQUE_CANARY not in _dump(failure)

                errlog.seek(0)
                stderr = errlog.read()
                assert OPAQUE_CANARY not in stderr
                assert STRICT_STDERR_NOTICE in stderr

                return {
                    "status": "PASS",
                    "sdk": "mcp 2.x",
                    "mode": "strict",
                    "tools_discovered": len(tools.tools),
                    "success_suppressed": True,
                    "structured_success_suppressed": True,
                    "error_suppressed": True,
                    "stderr_suppressed": True,
                    "opaque_canary_absent": True,
                }


def main() -> None:
    result = anyio.run(run_strict_demo)
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    main()
