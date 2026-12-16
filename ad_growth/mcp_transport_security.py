"""Zero-trust body, batch, response and rate-limit guards for the streamable MCP transport."""
from __future__ import annotations

import json
from typing import Any

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from ad_growth.security import rate_limiter


class MCPBodyTooLargeError(Exception):
    pass


async def read_limited_json_body(request: Request, max_bytes: int) -> Any:
    raw_length = request.headers.get("content-length", "").strip()
    if raw_length:
        try:
            if int(raw_length) > max_bytes:
                raise MCPBodyTooLargeError()
        except ValueError:
            pass
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > max_bytes:
            raise MCPBodyTooLargeError()
        chunks.append(chunk)
    return json.loads(b"".join(chunks))


def jsonrpc_error(message: str, error_code: str, *, code: int = -32000) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": None, "error": {"code": code, "message": message, "data": {"error_code": error_code}}}


def capped_json_response(payload: Any, headers: dict[str, str], max_response_bytes: int) -> Response:
    try:
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError):
        return JSONResponse(jsonrpc_error("MCP response is not JSON serializable", "ERR_MCP_RESPONSE_SERIALIZATION"), status_code=500, headers=headers)
    if len(body) > max_response_bytes:
        return JSONResponse(jsonrpc_error("MCP response exceeds the 4MB zero-trust response cap", "ERR_MCP_RESPONSE_TOO_LARGE"), status_code=413, headers=headers)
    return Response(content=body, media_type="application/json", headers=headers)


def principal_rate_key(principal: dict[str, Any]) -> str:
    auth_method = str(principal.get("auth_method") or "")
    if auth_method == "local_dev":
        return ""
    username = str(principal.get("username") or principal.get("role") or "unknown").replace(":", "_")
    return f"mcp:{auth_method or 'unknown'}:{username}"


def resource_rate_limited(principal: dict[str, Any], tool_name: str, max_requests: int) -> bool:
    key = principal_rate_key(principal)
    return bool(key) and not rate_limiter.allow(f"{key}:tool:{tool_name}", max_requests, 60)
