from __future__ import annotations

import asyncio
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from phoenix_rescue.catalog import Catalog
from phoenix_rescue.diagnosis import DiagnosisEngine, format_advice
from phoenix_rescue.models import Advice
from phoenix_rescue.redaction import redact_json, redact_text

DlpMode = Literal["redact", "strict"]

MAX_MESSAGE_BYTES = 4 * 1024 * 1024
MCP_META_KEY = "com.adagasolutions.phoenix/rescue"
DLP_META_KEY = "com.adagasolutions.phoenix/dlp"
STRICT_RESULT_NOTICE = (
    "Phoenix Rescue strict DLP: upstream tool result content was suppressed; "
    "the response is marked as an error to fail closed."
)
STRICT_ERROR_MESSAGE = (
    "Upstream tool call failed; its original message and data were suppressed by strict DLP."
)
STRICT_STDERR_NOTICE = "Phoenix Rescue strict DLP: upstream stderr line was suppressed."


@dataclass(frozen=True)
class PendingCall:
    request_id: Any
    tool: str


class StdioProxy:
    def __init__(
        self,
        command: Sequence[str],
        catalog: Catalog,
        *,
        dlp_mode: DlpMode = "redact",
    ) -> None:
        if not command:
            raise ValueError("An upstream command is required")
        self.command = tuple(command)
        self.dlp_mode = dlp_mode
        self.engine = DiagnosisEngine(catalog)
        self.pending: dict[str, PendingCall] = {}
        self.client_writer: asyncio.StreamWriter | None = None
        self.write_lock = asyncio.Lock()

    async def run(self) -> int:
        process = await asyncio.create_subprocess_exec(
            *self.command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            limit=MAX_MESSAGE_BYTES,
        )
        if process.stdin is None or process.stdout is None or process.stderr is None:
            process.kill()
            await process.wait()
            raise RuntimeError("Could not open upstream stdio pipes")

        client_reader, client_writer = await _open_client_stdio()
        self.client_writer = client_writer
        client_task = asyncio.create_task(self._pump_client(client_reader, process.stdin))
        upstream_task = asyncio.create_task(self._pump_upstream(process.stdout))
        stderr_task = asyncio.create_task(self._pump_stderr(process.stderr))
        tasks = (client_task, upstream_task, stderr_task)

        try:
            done, _ = await asyncio.wait(
                (client_task, upstream_task), return_when=asyncio.FIRST_COMPLETED
            )
            if client_task in done:
                client_task.result()
                process.stdin.close()
                try:
                    await asyncio.wait_for(process.wait(), timeout=2.0)
                except TimeoutError:
                    process.terminate()
                    await process.wait()
                return process.returncode or 0

            upstream_task.result()
            await self._fail_pending("Upstream MCP server closed its output stream")
            return process.returncode or 1
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if process.returncode is None:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), timeout=2.0)
                except TimeoutError:
                    process.kill()
                    await process.wait()
            client_writer.close()
            try:
                await client_writer.wait_closed()
            except (BrokenPipeError, ConnectionError):
                pass

    async def _pump_client(
        self, reader: asyncio.StreamReader, upstream_stdin: asyncio.StreamWriter
    ) -> None:
        while True:
            try:
                line = await reader.readline()
            except ValueError:
                await self._send_client(_error_response(None, -32700, "MCP message is too large"))
                return
            if not line:
                return
            if len(line) > MAX_MESSAGE_BYTES:
                await self._send_client(_error_response(None, -32700, "MCP message is too large"))
                return
            try:
                message = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError):
                await self._send_client(_error_response(None, -32700, "Invalid JSON-RPC message"))
                continue
            if isinstance(message, dict):
                self._track_tool_call(message)
            if not line.endswith(b"\n"):
                line += b"\n"
            upstream_stdin.write(line)
            await upstream_stdin.drain()

    async def _pump_upstream(self, reader: asyncio.StreamReader) -> None:
        while True:
            try:
                line = await reader.readline()
            except ValueError as exc:
                raise RuntimeError("Upstream MCP message exceeded the size limit") from exc
            if not line:
                return
            try:
                raw_message = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RuntimeError("Upstream MCP server emitted invalid JSON") from exc
            if not isinstance(raw_message, dict):
                raise RuntimeError("Upstream MCP message must be a JSON object")
            message = self._enrich_if_tool_error(raw_message)
            await self._send_client(message)

    async def _pump_stderr(self, reader: asyncio.StreamReader) -> None:
        while True:
            line = await reader.readline()
            if not line:
                return
            if self.dlp_mode == "strict":
                if line.strip():
                    print(STRICT_STDERR_NOTICE, file=sys.stderr, flush=True)
                continue
            safe_line = redact_text(line.decode("utf-8", errors="replace").rstrip())
            if safe_line:
                print(safe_line, file=sys.stderr, flush=True)

    def _track_tool_call(self, message: dict[str, Any]) -> None:
        if message.get("method") != "tools/call" or "id" not in message:
            return
        params = message.get("params")
        if not isinstance(params, dict):
            return
        tool = params.get("name")
        if isinstance(tool, str):
            key = _request_key(message["id"])
            self.pending[key] = PendingCall(request_id=message["id"], tool=tool)

    def _enrich_if_tool_error(self, message: dict[str, Any]) -> dict[str, Any]:
        key = _request_key(message.get("id")) if "id" in message else None
        pending = self.pending.pop(key, None) if key is not None else None
        if pending is None:
            return message

        result = message.get("result")
        error = message.get("error")
        if self.dlp_mode == "strict":
            if isinstance(result, dict):
                advice = None
                if result.get("isError") is True:
                    advice = self.engine.diagnose(pending.tool, _result_error_text(result))
                return _strict_tool_result(advice, request_id=pending.request_id)
            if isinstance(error, dict):
                advice = self.engine.diagnose(pending.tool, _jsonrpc_error_text(error))
                return _strict_jsonrpc_error(message, advice, request_id=pending.request_id)
            advice = self.engine.diagnose(pending.tool, "Malformed upstream tool response")
            return _strict_jsonrpc_error(message, advice, request_id=pending.request_id)
        if isinstance(result, dict) and result.get("isError") is True:
            advice = self.engine.diagnose(pending.tool, _result_error_text(result))
            return _enrich_result(message, advice)
        if isinstance(error, dict):
            advice = self.engine.diagnose(pending.tool, _jsonrpc_error_text(error))
            return _enrich_jsonrpc_error(message, advice)
        return message

    async def _fail_pending(self, reason: str) -> None:
        pending_calls = list(self.pending.values())
        self.pending.clear()
        for call in pending_calls:
            await self._send_client(
                _error_response(call.request_id, -32603, reason, tool=call.tool)
            )

    async def _send_client(self, message: dict[str, Any]) -> None:
        if self.client_writer is None:
            raise RuntimeError("Client output is not initialized")
        payload = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
        async with self.write_lock:
            self.client_writer.write(payload)
            await self.client_writer.drain()


def _strict_dlp_metadata() -> dict[str, str]:
    return {"mode": "strict", "upstream_content": "suppressed"}


def _strict_tool_result(advice: Advice | None, *, request_id: Any) -> dict[str, Any]:
    dlp_metadata = _strict_dlp_metadata()
    dlp_metadata["upstream_result"] = "error" if advice is not None else "success"
    metadata: dict[str, Any] = {DLP_META_KEY: dlp_metadata}
    if advice is None:
        text = STRICT_RESULT_NOTICE
    else:
        text = format_advice(advice)
        metadata[MCP_META_KEY] = advice.to_dict()
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "result": {
            "content": [{"type": "text", "text": text}],
            "isError": True,
            "_meta": metadata,
        },
    }


def _strict_jsonrpc_error(
    message: dict[str, Any], advice: Advice, *, request_id: Any
) -> dict[str, Any]:
    raw_error = message.get("error")
    code = raw_error.get("code") if isinstance(raw_error, dict) else None
    if not isinstance(code, int) or isinstance(code, bool):
        code = -32603
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {
            "code": code,
            "message": STRICT_ERROR_MESSAGE,
            "data": {
                "phoenix_rescue": advice.to_dict(),
                DLP_META_KEY: _strict_dlp_metadata(),
            },
        },
    }


def _enrich_result(message: dict[str, Any], advice: Advice) -> dict[str, Any]:
    safe_message: dict[str, Any] = redact_json(message)
    result = safe_message["result"]
    metadata = result.get("_meta")
    if not isinstance(metadata, dict):
        metadata = {}
        result["_meta"] = metadata
    metadata[MCP_META_KEY] = advice.to_dict()
    content = result.get("content")
    if not isinstance(content, list):
        content = []
        result["content"] = content
    content.append({"type": "text", "text": format_advice(advice)})
    return safe_message


def _enrich_jsonrpc_error(message: dict[str, Any], advice: Advice) -> dict[str, Any]:
    safe_message: dict[str, Any] = redact_json(message)
    error = safe_message["error"]
    data = error.get("data")
    if not isinstance(data, dict):
        data = {}
        error["data"] = data
    data["phoenix_rescue"] = advice.to_dict()
    return safe_message


def _result_error_text(result: dict[str, Any]) -> str:
    content = result.get("content")
    if isinstance(content, list):
        texts = [
            item["text"]
            for item in content
            if (
                isinstance(item, dict)
                and item.get("type") == "text"
                and isinstance(item.get("text"), str)
            )
        ]
        if texts:
            return "\n".join(texts)
    return json.dumps(result, ensure_ascii=False)


def _jsonrpc_error_text(error: dict[str, Any]) -> str:
    message = error.get("message", "")
    data = error.get("data", "")
    if isinstance(message, str):
        return f"{message}\n{json.dumps(data, ensure_ascii=False)}"
    return json.dumps(error, ensure_ascii=False)


def _request_key(request_id: Any) -> str:
    return json.dumps(request_id, ensure_ascii=False, separators=(",", ":"))


def _error_response(
    request_id: Any, code: int, message: str, *, tool: str | None = None
) -> dict[str, Any]:
    data: dict[str, Any] = {}
    if tool is not None:
        data["tool"] = tool
    response: dict[str, Any] = {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }
    if data:
        response["error"]["data"] = data
    return response


async def _open_client_stdio() -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader(limit=MAX_MESSAGE_BYTES)
    reader_protocol = asyncio.StreamReaderProtocol(reader)
    await loop.connect_read_pipe(lambda: reader_protocol, sys.stdin.buffer)
    write_protocol = asyncio.StreamReaderProtocol(asyncio.StreamReader())
    write_transport, _ = await loop.connect_write_pipe(lambda: write_protocol, sys.stdout.buffer)
    writer = asyncio.StreamWriter(write_transport, write_protocol, None, loop)
    return reader, writer
