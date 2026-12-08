"""A deliberately small stdio MCP implementation for local FabSync servers."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from typing import Any, Callable, Iterable, TextIO


JsonObject = dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    structured: JsonObject
    content: list[JsonObject]


ToolHandler = Callable[[JsonObject], JsonObject | ToolResult]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: JsonObject
    handler: ToolHandler
    annotations: JsonObject | None = None

    def definition(self) -> JsonObject:
        result = {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }
        if self.annotations is not None:result['annotations']=self.annotations
        return result


def _write(message: JsonObject, output: TextIO) -> None:
    output.write(json.dumps(message, separators=(",", ":")) + "\n")
    output.flush()


def _response(request_id: Any, result: JsonObject) -> JsonObject:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id: Any, code: int, message: str) -> JsonObject:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": code, "message": message},
    }


def serve(
    tools: Iterable[Tool],
    *,
    server_name: str,
    version: str,
    input_stream: TextIO | None = None,
    output_stream: TextIO | None = None,
) -> None:
    """Serve the MCP subset needed by Codex over newline-delimited stdio."""

    input_stream = input_stream or sys.stdin
    output_stream = output_stream or sys.stdout
    tool_map = {tool.name: tool for tool in tools}

    for raw_line in input_stream:
        try:
            message = json.loads(raw_line)
        except json.JSONDecodeError:
            _write(_error(None, -32700, "Parse error"), output_stream)
            continue

        method = message.get("method")
        request_id = message.get("id")
        params = message.get("params") or {}

        # Notifications have no response.
        if request_id is None:
            continue

        if method == "initialize":
            protocol_version = params.get("protocolVersion", "2024-11-05")
            result = {
                "protocolVersion": protocol_version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": server_name, "version": version},
            }
            _write(_response(request_id, result), output_stream)
        elif method == "ping":
            _write(_response(request_id, {}), output_stream)
        elif method == "tools/list":
            _write(
                _response(
                    request_id,
                    {"tools": [tool.definition() for tool in tool_map.values()]},
                ),
                output_stream,
            )
        elif method == "tools/call":
            name = params.get("name")
            tool = tool_map.get(name)
            if tool is None:
                _write(_error(request_id, -32602, f"Unknown tool: {name}"), output_stream)
                continue
            try:
                result = tool.handler(params.get("arguments") or {})
                extra = result.content if isinstance(result,ToolResult) else []
                result = result.structured if isinstance(result,ToolResult) else result
                payload = {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(result, sort_keys=True),
                        }
                    ] + extra,
                    "structuredContent": result,
                    "isError": False,
                }
            except Exception as exc:  # MCP tool failures are returned to the agent.
                payload = {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                }
            _write(_response(request_id, payload), output_stream)
        else:
            _write(_error(request_id, -32601, f"Method not found: {method}"), output_stream)

