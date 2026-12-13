"""Zero-local-DuckDB newline-JSONRPC stdio -> remote Streamable HTTP MCP proxy."""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, TextIO

import httpx

DEFAULT_REMOTE_URL = "https://aigc.sagegogo.com/mcp"


def _jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def post_jsonrpc(message: dict[str, Any] | list[Any], *, remote_url: str, token: str = "", toolsets: str = "", timeout_sec: float = 65.0, client: Any = None) -> tuple[int, Any]:
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if token.strip():
        headers["Authorization"] = "Bearer " + token.strip()
    if toolsets.strip():
        headers["X-MCP-Toolsets"] = toolsets.strip()
    owns_client = client is None
    http_client = client or httpx.Client(timeout=timeout_sec, follow_redirects=True)
    try:
        response = http_client.post(remote_url, json=message, headers=headers)
        if response.status_code == 202 or not response.content:
            return response.status_code, None
        response.raise_for_status()
        return response.status_code, response.json()
    finally:
        if owns_client and hasattr(http_client, "close"):
            http_client.close()


def run_stdio_http_proxy(*, remote_url: str, token: str = "", toolsets: str = "", input_stream: TextIO | None = None, output_stream: TextIO | None = None, error_stream: TextIO | None = None, client: Any = None) -> int:
    """Forward newline-delimited JSON-RPC frames. stdout remains protocol-clean."""
    source = input_stream or sys.stdin
    sink = output_stream or sys.stdout
    errors = error_stream or sys.stderr
    for line_number, raw_line in enumerate(source, 1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
            if not isinstance(message, (dict, list)):
                raise ValueError("top-level JSON-RPC value must be an object or batch array")
            status, payload = post_jsonrpc(message, remote_url=remote_url, token=token, toolsets=toolsets, client=client)
            if payload is not None:
                sink.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
                sink.flush()
        except json.JSONDecodeError as exc:
            sink.write(json.dumps(_jsonrpc_error(None, -32700, f"Parse error: {exc}"), separators=(",", ":")) + "\n")
            sink.flush()
        except Exception as exc:
            errors.write(f"ad-growth-mcp-proxy line {line_number}: {type(exc).__name__}: {exc}\n")
            errors.flush()
            sink.write(json.dumps(_jsonrpc_error(None, -32000, f"Remote MCP transport error: {type(exc).__name__}"), ensure_ascii=False, separators=(",", ":")) + "\n")
            sink.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AD-Growth MCP stdio remote thin proxy")
    parser.add_argument("--remote", nargs="?", const=os.getenv("AD_GROWTH_REMOTE_URL", DEFAULT_REMOTE_URL), default=os.getenv("AD_GROWTH_REMOTE_URL", DEFAULT_REMOTE_URL))
    parser.add_argument("--toolsets", default=os.getenv("MCP_TOOLSETS", ""))
    parser.add_argument("--token", default=os.getenv("AD_GROWTH_MCP_TOKEN", ""))
    args = parser.parse_args(argv)
    return run_stdio_http_proxy(remote_url=args.remote, token=args.token, toolsets=args.toolsets)


if __name__ == "__main__":
    raise SystemExit(main())
