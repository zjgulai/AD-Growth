"""Self-contained MCP Streamable HTTP JSON-RPC/SSE gateway mounted inside app.py."""
from __future__ import annotations

import asyncio
import json
import math
import sys
import uuid
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from ad_growth.mcp_auth import delete_mcp_role_token, list_mcp_role_tokens, save_mcp_role_token
from ad_growth.mcp_catalog_meta import (
    CANONICAL_MCP_URL,
    HEAVY_ASYNC_TOOLS,
    MCP_PROTOCOL_VERSION,
    MCP_SERVER_NAME,
    MCP_SERVER_VERSION,
    TOOL_METADATA,
    build_public_manifest,
    parse_toolset_selection,
    role_allows,
    selected_tool_names,
)
from ad_growth.mcp_jobs import DEFAULT_WAIT_BUDGET_SEC, get_job_registry
from ad_growth.mcp_transport_security import MCPBodyTooLargeError, capped_json_response, jsonrpc_error, principal_rate_key, read_limited_json_body, resource_rate_limited
from ad_growth.security import rate_limiter

MAX_MCP_REQUEST_BODY_BYTES = 12 * 1024 * 1024
MAX_MCP_BATCH_MESSAGES = 16
MAX_MCP_RESPONSE_BYTES = 4 * 1024 * 1024
MCP_RPC_RATE_LIMIT_PER_MIN = 120
MCP_RESOURCE_TOOL_RATE_LIMIT_PER_MIN = 12
MCP_RESOURCE_INTENSIVE_TOOLS = set(HEAVY_ASYNC_TOOLS) | {"plan_momcozy_affiliate_poaching_counter_offer", "uncloak_and_attribute_suspicious_ad_url"}


def _dump(obj: Any) -> dict[str, Any]:
    return obj.model_dump(mode="json", by_alias=True, exclude_none=True) if hasattr(obj, "model_dump") else obj


def _text_content(text: str) -> list[dict[str, str]]:
    return [{"type": "text", "text": text}]


def _tool_result(text: str, *, is_error: bool = False) -> dict[str, Any]:
    return {"content": _text_content(text), "isError": is_error}


def _json_error_payload(status: str, message: str, **extra: Any) -> str:
    return json.dumps({"status": status, "message": message, **extra}, ensure_ascii=False, allow_nan=False)


def _request_principal(request: Request) -> dict[str, Any]:
    return getattr(request.state, "mcp_principal", None) or {"role": "admin", "username": "local-admin", "auth_method": "local_dev"}


def _selection_or_error(request: Request) -> tuple[list[str] | None, str]:
    raw = request.query_params.get("toolsets") or request.headers.get("x-mcp-toolsets", "")
    try:
        selected = selected_tool_names(raw) if raw.strip() else None
        return selected, ""
    except ValueError as exc:
        return None, str(exc)


def _role_error(tool_name: str, role: str, required_role: str) -> dict[str, Any]:
    return _tool_result(_json_error_payload("ERR_MCP_FORBIDDEN_ROLE", "当前 MCP 角色无权调用该工具。", tool_name=tool_name, requester_role=role, required_role=required_role), is_error=True)


def _dynamic_required_role(tool_name: str, arguments: dict[str, Any]) -> str:
    base = str(TOOL_METADATA.get(tool_name, {}).get("required_role", "admin"))
    if tool_name == "reconcile_third_party_orders_csv" and (
        str(arguments.get("csv_path") or "").strip() or str(arguments.get("csv_text") or "").strip() or bool(arguments.get("reset"))
    ):
        return "operator"
    if tool_name == "uncloak_and_attribute_suspicious_ad_url" and bool(arguments.get("allow_network")):
        return "operator"
    if tool_name == "manage_brand_violation_case_and_dossier":
        act = str(arguments.get("action") or "list").strip().lower()
        return "guest" if act in {"list", "dossier"} else "operator"
    if tool_name == "scan_competitor_product_launches":
        act = str(arguments.get("action") or "summary").strip().lower()
        return "guest" if act in {"summary", "intercept_keywords"} else "operator"
    if tool_name == "analyze_category_search_pool_and_dislocation":
        return "operator" if bool(arguments.get("persist")) else "guest"
    if tool_name == "export_category_12group_wordlist_and_strategy":
        act = str(arguments.get("action") or "summary").strip().lower()
        return "guest" if act in {"summary", "export_csv"} else "operator"
    if tool_name == "analyze_competitor_affiliate_landscape":
        missing = object()
        raw_cost = arguments.get("max_cost_usd", missing)
        try:
            requested_cost = 0.0 if raw_cost is missing else math.nan if raw_cost is None or (isinstance(raw_cost, str) and not raw_cost.strip()) else float(raw_cost)
        except (TypeError, ValueError):
            requested_cost = math.nan
        pure_summary = (
            not str(arguments.get("csv_text") or "").strip()
            and not bool(arguments.get("refresh"))
            and math.isfinite(requested_cost)
            and requested_cost == 0.0
        )
        return "guest" if pure_summary else "operator"
    return base


def _wait_budget(request: Request) -> float:
    if request.headers.get("x-mcp-prefer-async", "").strip().lower() in {"1", "true", "yes"}:
        return 0.0
    raw = request.headers.get("x-mcp-wait-budget-sec", "").strip()
    if not raw:
        return DEFAULT_WAIT_BUDGET_SEC
    try:
        return max(0.0, min(50.0, float(raw)))
    except (TypeError, ValueError):
        return DEFAULT_WAIT_BUDGET_SEC


def _sage_context(request: Request) -> dict[str, str]:
    return {
        key: request.headers.get(header, "").strip()
        for key, header in (("actor", "x-sage-actor"), ("workspace", "x-sage-workspace"))
        if request.headers.get(header, "").strip()
    }


async def _call_registered_tool(mcp: Any, tool_name: str, arguments: dict[str, Any]) -> str:
    tool = mcp._tool_manager.get_tool(tool_name)

    async def invoke() -> Any:
        return await mcp._tool_manager.call_tool(tool_name, arguments, context=None, convert_result=False)

    def invoke_sync_in_thread() -> Any:
        return asyncio.run(invoke())

    # FastMCP executes sync Python functions inline. Offload them so bounded async handoff
    # can fire while a heavy synchronous scrape/export continues in its worker thread.
    result = await invoke() if getattr(tool, "is_async", False) else await asyncio.to_thread(invoke_sync_in_thread)
    if isinstance(result, tuple) and result and isinstance(result[0], list):
        parts = [getattr(item, "text", "") for item in result[0]]
        return "\n".join(str(part) for part in parts if part)
    if isinstance(result, list):
        parts = [getattr(item, "text", str(item)) for item in result]
        return "\n".join(str(part) for part in parts if part)
    return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, allow_nan=False)


async def _execute_tool(request: Request, mcp: Any, store: Any, principal: dict[str, Any], tool_name: str, arguments: dict[str, Any], selected_names: list[str] | None) -> dict[str, Any]:
    role = str(principal.get("role", "guest"))
    if tool_name not in TOOL_METADATA:
        raise KeyError(tool_name)
    if selected_names is not None and tool_name not in selected_names:
        return _tool_result(_json_error_payload("ERR_MCP_TOOLSET_NOT_ENABLED", "该工具未包含在当前启用的 MCP toolsets 中。", tool_name=tool_name), is_error=True)
    required_role = _dynamic_required_role(tool_name, arguments)
    if not role_allows(role, required_role):
        return _role_error(tool_name, role, required_role)
    if tool_name in MCP_RESOURCE_INTENSIVE_TOOLS and resource_rate_limited(principal, tool_name, MCP_RESOURCE_TOOL_RATE_LIMIT_PER_MIN):
        return _tool_result(_json_error_payload("ERR_MCP_RATE_LIMITED", "该 MCP 工具调用超过每分钟资源安全上限。", tool_name=tool_name), is_error=True)
    registry = get_job_registry()
    if tool_name == "get_mcp_job_status":
        payload = await registry.wait_status(str(arguments.get("job_id", "")), float(arguments.get("wait_up_to_sec", 15.0) or 0.0), role)
        return _tool_result(json.dumps(payload, ensure_ascii=False, allow_nan=False), is_error=str(payload.get("status", "")).startswith("ERR_"))
    if tool_name == "cancel_mcp_job":
        payload = await registry.cancel(str(arguments.get("job_id", "")), role)
        return _tool_result(json.dumps(payload, ensure_ascii=False, allow_nan=False), is_error=str(payload.get("status", "")).startswith("ERR_"))

    async def runner() -> str:
        return await _call_registered_tool(mcp, tool_name, arguments)

    if tool_name in HEAVY_ASYNC_TOOLS:
        outcome, result, job = await registry.run_bounded(tool_name, required_role, role, _wait_budget(request), runner, sage_context=_sage_context(request))
        if outcome == "queue_full":
            return _tool_result(_json_error_payload("ERR_MCP_JOB_QUEUE_FULL", "全局最多允许 4 个 MCP 重型任务并发运行；请稍后重试或取消既有任务。", tool_name=tool_name, max_running_jobs=registry.max_running), is_error=True)
        if outcome == "accepted_async" and job is not None:
            envelope = {"status": "ACCEPTED_ASYNC_RUNNING", "job_id": job["job_id"], "tool_name": tool_name, "waited_sec": _wait_budget(request), "poll_tool": "get_mcp_job_status", "recommended_wait_up_to_sec": 15.0, "message": "任务超过单次同步等待窗口仍在后台安全执行，请调用 get_mcp_job_status 获取最终结果。"}
            return _tool_result(json.dumps(envelope, ensure_ascii=False, allow_nan=False), is_error=False)
        return _tool_result(str(result), is_error=False)
    return _tool_result(await runner(), is_error=False)


def build_mcp_http_router(mcp: Any, store: Any) -> APIRouter:
    router = APIRouter()

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    async def handle_rpc(request: Request, msg: dict[str, Any], principal: dict[str, Any], selected_names: list[str] | None) -> tuple[dict[str, Any] | None, dict[str, str]]:
        method = str(msg.get("method", ""))
        req_id = msg.get("id")
        params = msg.get("params") or {}
        headers: dict[str, str] = {}
        if "id" not in msg:
            return None, headers
        try:
            if method == "initialize":
                session_id = uuid.uuid4().hex
                headers["Mcp-Session-Id"] = session_id
                requested_version = str(params.get("protocolVersion") or MCP_PROTOCOL_VERSION)
                result = {"protocolVersion": requested_version, "capabilities": {"tools": {"listChanged": False}, "resources": {"listChanged": False}, "prompts": {"listChanged": False}}, "serverInfo": {"name": MCP_SERVER_NAME, "version": MCP_SERVER_VERSION}, "instructions": f"AD-Growth EMG-MCP v1.0；{CANONICAL_MCP_URL} 为投放诊断/雷达/合规/数据路由引擎。"}
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                tools = []
                for item in await mcp.list_tools():
                    meta = TOOL_METADATA.get(item.name, {})
                    if selected_names is not None and item.name not in selected_names:
                        continue
                    if not role_allows(str(principal.get("role", "guest")), str(meta.get("required_role", "admin"))):
                        continue
                    tools.append(_dump(item))
                result = {"tools": tools}
            elif method == "tools/call":
                tool_name = str(params.get("name", ""))
                arguments = params.get("arguments") or {}
                if tool_name not in TOOL_METADATA:
                    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown tool: {tool_name}", "data": {"error_code": "ERR_MCP_UNKNOWN_TOOL"}}}, headers
                try:
                    result = await _execute_tool(request, mcp, store, principal, tool_name, arguments, selected_names)
                except Exception as exc:
                    result = _tool_result(f"Error executing tool {tool_name}: {type(exc).__name__}: {exc}", is_error=True)
            elif method == "resources/list":
                result = {"resources": [_dump(item) for item in await mcp.list_resources()]}
            elif method == "resources/read":
                uri = str(params.get("uri", ""))
                try:
                    contents = []
                    for item in await mcp.read_resource(uri):
                        text = item.content.decode("utf-8", errors="replace") if isinstance(item.content, bytes) else str(item.content)
                        contents.append({"uri": uri, "mimeType": item.mime_type or "application/json", "text": text})
                    result = {"contents": contents}
                except Exception as exc:
                    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc), "data": {"error_code": "ERR_MCP_UNKNOWN_RESOURCE"}}}, headers
            elif method == "prompts/list":
                result = {"prompts": [_dump(item) for item in await mcp.list_prompts()]}
            elif method == "prompts/get":
                try:
                    prompt_result = await mcp.get_prompt(str(params.get("name", "")), params.get("arguments") or {})
                    result = _dump(prompt_result)
                except Exception as exc:
                    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc), "data": {"error_code": "ERR_MCP_UNKNOWN_PROMPT"}}}, headers
            else:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}, headers
            return {"jsonrpc": "2.0", "id": req_id, "result": result}, headers
        except ValueError as exc:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc)}}, headers

    @router.post("/mcp")
    async def mcp_post(request: Request) -> Response:
        principal = _request_principal(request)
        selected_names, selection_error = _selection_or_error(request)
        if selection_error:
            return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32602, "message": selection_error, "data": {"error_code": "ERR_MCP_UNKNOWN_TOOLSET"}}}, status_code=400)
        try:
            body = await read_limited_json_body(request, MAX_MCP_REQUEST_BODY_BYTES)
        except MCPBodyTooLargeError:
            return JSONResponse(jsonrpc_error("MCP request body exceeds the 12MB zero-trust transport cap", "ERR_MCP_BODY_TOO_LARGE"), status_code=413)
        except Exception:
            return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}, status_code=400)
        is_batch = isinstance(body, list)
        messages = body if is_batch else [body]
        if not messages or any(not isinstance(item, dict) for item in messages):
            return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}, status_code=400)
        if len(messages) > MAX_MCP_BATCH_MESSAGES:
            return JSONResponse(jsonrpc_error("MCP JSON-RPC batch exceeds the 16-message zero-trust cap", "ERR_MCP_BATCH_TOO_LARGE", code=-32600), status_code=400)
        rate_key = principal_rate_key(principal)
        if rate_key:
            for _ in messages:
                if not rate_limiter.allow(f"{rate_key}:rpc", MCP_RPC_RATE_LIMIT_PER_MIN, 60):
                    return JSONResponse(jsonrpc_error("MCP RPC rate limit exceeded for this principal", "ERR_MCP_RATE_LIMITED"), status_code=429)
        replies: list[dict[str, Any]] = []
        headers: dict[str, str] = {}
        for msg in messages:
            reply, msg_headers = await handle_rpc(request, msg, principal, selected_names)
            headers.update(msg_headers)
            if reply is not None:
                replies.append(reply)
        if not replies:
            return Response(status_code=202, headers=headers)
        payload: Any = replies if is_batch else replies[0]
        return capped_json_response(payload, headers, MAX_MCP_RESPONSE_BYTES)

    @router.get("/mcp")
    async def mcp_get(request: Request) -> Any:
        if "text/event-stream" in request.headers.get("accept", "").lower():
            async def events():
                yield ": ad-growth-mcp-connected\n\n"
                while True:
                    yield "event: ping\ndata: {}\n\n"
                    await asyncio.sleep(15)
            return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
        return {"status": "ok", "serverInfo": {"name": MCP_SERVER_NAME, "version": MCP_SERVER_VERSION}, "canonical_mcp_url": CANONICAL_MCP_URL, "transports": ["streamable-http", "stdio-proxy"]}

    @router.delete("/mcp")
    async def mcp_delete() -> dict[str, Any]:
        return {"status": "session_closed"}

    @router.get("/api/v4/mcp-manifest")
    async def mcp_manifest() -> dict[str, Any]:
        return build_public_manifest()

    @router.get("/.well-known/mcp.json")
    async def mcp_well_known() -> dict[str, Any]:
        return build_public_manifest()

    def _token_principal(request: Request) -> dict[str, Any]:
        return _request_principal(request)

    @router.get("/api/v4/mcp-tokens")
    async def get_mcp_tokens(request: Request) -> Any:
        if str(_token_principal(request).get("role")) != "admin":
            return JSONResponse({"error": "Admin role required"}, status_code=403)
        return list_mcp_role_tokens(active_store())

    async def _save_tokens(request: Request, role: str = "") -> Any:
        if str(_token_principal(request).get("role")) != "admin":
            return JSONResponse({"error": "Admin role required"}, status_code=403)
        body = await request.json()
        try:
            if isinstance(body.get("tokens"), dict):
                saved = [save_mcp_role_token(active_store(), str(r), str(tok), updated_by=str(_token_principal(request).get("username", "admin"))) for r, tok in body["tokens"].items()]
                return {"status": "saved", "tokens": saved, "zero_plaintext_echo": True}
            target_role = role or str(body.get("role", ""))
            return save_mcp_role_token(active_store(), target_role, str(body.get("token", "")), updated_by=str(_token_principal(request).get("username", "admin")))
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    @router.put("/api/v4/mcp-tokens")
    async def put_mcp_tokens(request: Request) -> Any:
        return await _save_tokens(request)

    @router.post("/api/v4/mcp-tokens")
    async def post_mcp_tokens(request: Request) -> Any:
        return await _save_tokens(request)

    @router.put("/api/v4/mcp-tokens/{role}")
    async def put_mcp_token_role(role: str, request: Request) -> Any:
        return await _save_tokens(request, role)

    @router.delete("/api/v4/mcp-tokens/{role}")
    async def delete_mcp_token_role(role: str, request: Request) -> Any:
        if str(_token_principal(request).get("role")) != "admin":
            return JSONResponse({"error": "Admin role required"}, status_code=403)
        try:
            delete_mcp_role_token(active_store(), role)
            return {"status": "deleted", "role": role, "zero_plaintext_echo": True}
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)

    return router
