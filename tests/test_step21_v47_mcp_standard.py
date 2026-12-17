"""Step 21 / v4.7-mcp-standard acceptance tests: EMG-MCP catalog, HTTP transport, RBAC, async jobs."""
import asyncio
import json
import re
import time
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

import app as app_module
import daily_patrol
import mcp_server
from ad_growth import data_hub_store as hub
from ad_growth.mcp_auth import MCP_TOKEN_TABLE
from ad_growth.mcp_catalog_meta import (
    ALWAYS_VISIBLE_TOOLS,
    HEAVY_ASYNC_TOOLS,
    RESOURCE_DEFINITIONS,
    PROMPT_DEFINITIONS,
    TOOL_METADATA,
    TOOLSET_ORDER,
    build_public_manifest,
    selected_tool_names,
)
from ad_growth.mcp_jobs import get_job_registry
from ad_growth.security import rate_limiter
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = REPO_ROOT / "data"
TOKENS = {"admin": "adm-v47-token-001", "operator": "op-v47-token-001", "guest": "guest-v47-token-001"}


@pytest.fixture()
def mcp_auth_env(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "v47-session-secret-32chars-minimum!")
    monkeypatch.setenv("MCP_ADMIN_TOKEN", TOKENS["admin"])
    monkeypatch.setenv("MCP_OPERATOR_TOKEN", TOKENS["operator"])
    monkeypatch.setenv("MCP_GUEST_TOKEN", TOKENS["guest"])
    monkeypatch.setenv("COOKIE_SECURE", "false")
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def rpc(method, params=None, req_id=1):
    return {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}


def call_tool(name, arguments=None, req_id=3):
    return rpc("tools/call", {"name": name, "arguments": arguments or {}}, req_id)


def tool_text(response):
    return response.json()["result"]["content"][0]["text"]


def test_mcp_catalog_covers_all_55_tools_with_100pct_annotations_and_6_toolsets():
    registered = set(mcp_server.mcp._tool_manager._tools)
    assert len(TOOL_METADATA) == 60
    assert set(TOOL_METADATA) == registered
    assert len(TOOLSET_ORDER) == 6
    assert len(RESOURCE_DEFINITIONS) == 6
    assert len(PROMPT_DEFINITIONS) == 4
    for name, meta in TOOL_METADATA.items():
        tool = mcp_server.mcp._tool_manager._tools[name]
        ann = tool.annotations
        assert meta["toolset"] in TOOLSET_ORDER
        assert meta["required_role"] in {"guest", "operator", "admin"}
        assert all(isinstance(getattr(ann, key), bool) for key in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"))
        assert tool.meta["toolset"] == meta["toolset"]
        assert tool.meta["requiredRole"] == meta["required_role"]
    assert sum(1 for meta in TOOL_METADATA.values() if meta.get("supports_async_handoff")) == 13
    assert set(HEAVY_ASYNC_TOOLS) == {name for name, meta in TOOL_METADATA.items() if meta.get("supports_async_handoff")}
    manifest = build_public_manifest()
    assert manifest["tool_count"] == 60 and manifest["resource_count"] == 6 and manifest["prompt_count"] == 4
    assert manifest["canonical_mcp_url"] == "https://aigc.sagegogo.com/mcp"
    assert "ad.sagegogo.com/mcp/" in manifest["domain_separation"]


def test_streamable_http_mcp_initialize_ping_and_progressive_toolset_filtering():
    with TestClient(app_module.app) as client:
        init = client.post("/mcp", json=rpc("initialize", {"protocolVersion": "2025-03-26"}))
        assert init.status_code == 200
        assert init.headers.get("mcp-session-id")
        assert init.json()["result"]["serverInfo"]["version"] == "5.0.1-live-collection"
        assert client.post("/mcp", json=rpc("ping")).json()["result"] == {}
        batch = client.post("/mcp", json=[rpc("ping", req_id=20), rpc("ping", req_id=21)])
        assert batch.status_code == 200 and len(batch.json()) == 2
        notification = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        assert notification.status_code == 202
        full = client.post("/mcp", json=rpc("tools/list", req_id=2)).json()["result"]["tools"]
        assert len(full) == 60
        assert all("annotations" in item for item in full)
        filtered_resp = client.post("/mcp?toolsets=meta_ops", json=rpc("tools/list", req_id=4))
        filtered = filtered_resp.json()["result"]["tools"]
        expected = set(selected_tool_names("meta_ops"))
        assert {item["name"] for item in filtered} == expected
        assert ALWAYS_VISIBLE_TOOLS.issubset({item["name"] for item in filtered})
        assert len(filtered) <= 13
        smaller = len(json.dumps(filtered)) < len(json.dumps(full))
        assert smaller
        with client.stream("GET", "/mcp", headers={"Accept": "text/event-stream"}) as sse:
            assert sse.status_code == 200
            assert sse.headers["content-type"].startswith("text/event-stream")
            lines_iter = sse.iter_lines()
            assert next(lines_iter).startswith(": ad-growth-mcp-connected")


def test_streamable_http_mcp_resources_and_prompts_zero_secret_leakage(monkeypatch):
    secret_values = ["mcp-admin-plaintext-secret-991", "provider-plaintext-secret-992"]
    monkeypatch.setenv("MCP_ADMIN_TOKEN", secret_values[0])
    monkeypatch.setenv("PROXY_API_KEY", secret_values[1])
    with TestClient(app_module.app) as client:
        resources = client.post("/mcp", json=rpc("resources/list")).json()["result"]["resources"]
        assert len(resources) == 6
        body = json.dumps(resources, ensure_ascii=False)
        for row in resources:
            read = client.post("/mcp", json=rpc("resources/read", {"uri": row["uri"]}, 10))
            assert read.status_code == 200
            contents = read.json()["result"]["contents"]
            assert contents and contents[0]["text"]
            body += contents[0]["text"]
        prompts = client.post("/mcp", json=rpc("prompts/list")).json()["result"]["prompts"]
        assert len(prompts) == 4
        for row in prompts:
            got = client.post("/mcp", json=rpc("prompts/get", {"name": row["name"], "arguments": {}}, 11))
            assert got.status_code == 200
            body += json.dumps(got.json()["result"], ensure_ascii=False)
        for secret in secret_values:
            assert secret not in body


def test_mcp_three_role_bearer_rbac_and_query_token_rejection(mcp_auth_env):
    with TestClient(app_module.app) as client:
        unauthorized = client.post("/mcp", json=rpc("tools/list"))
        assert unauthorized.status_code == 401 and unauthorized.headers["X-Content-Type-Options"] == "nosniff"
        assert client.post("/mcp?token=x", json=rpc("tools/list"), headers={"Authorization": "Bearer " + TOKENS["admin"]}).status_code == 401
        guest = {"Authorization": "Bearer " + TOKENS["guest"]}
        operator = {"Authorization": "Bearer " + TOKENS["operator"]}
        admin = {"Authorization": "Bearer " + TOKENS["admin"]}
        guest_tools = client.post("/mcp", json=rpc("tools/list"), headers=guest).json()["result"]["tools"]
        assert 0 < len(guest_tools) < 60
        readonly = client.post("/mcp", json=call_tool("run_cross_domain_trigger_hub"), headers=guest)
        assert readonly.status_code == 200 and readonly.json()["result"]["isError"] is False
        forbidden = client.post("/mcp", json=call_tool("record_executed_ticket_action", {"ad_id": "A", "sku_code": "M5", "channel": "tiktok_shop", "priority": "P1", "action_detail": "x", "baseline_cpa_usd": 1, "baseline_roas": 1}), headers=guest)
        assert forbidden.json()["result"]["isError"] is True
        assert "ERR_MCP_FORBIDDEN_ROLE" in tool_text(forbidden)
        op_forbidden = client.post("/mcp", json=call_tool("update_runtime_config", {"params_patch": {"ceo_roas_green_min": 2.0}, "dry_run": True}), headers=operator)
        assert "ERR_MCP_FORBIDDEN_ROLE" in tool_text(op_forbidden)
        admin_ok = client.post("/mcp", json=call_tool("update_runtime_config", {"params_patch": {"ceo_roas_green_min": 2.0}, "dry_run": True}), headers=admin)
        assert admin_ok.json()["result"]["isError"] is False
        assert "dry_run_preview" in tool_text(admin_ok)


def test_mcp_role_tokens_web_vault_encrypted_at_rest_and_admin_only_api(mcp_auth_env, tmp_path, monkeypatch):
    store = AdGrowthStore(str(tmp_path / "mcp-tokens.duckdb"))
    monkeypatch.setattr(app_module, "store", store)
    secret = "<test-only-operator-token-7777>"
    admin = {"Authorization": "Bearer " + TOKENS["admin"]}
    operator = {"Authorization": "Bearer " + TOKENS["operator"]}
    with TestClient(app_module.app) as client:
        assert client.get("/api/v4/mcp-tokens", headers=operator).status_code == 403
        saved = client.put("/api/v4/mcp-tokens", json={"role": "operator", "token": secret}, headers=admin)
        assert saved.status_code == 200
        assert secret not in saved.text
        listed = client.get("/api/v4/mcp-tokens", headers=admin)
        assert listed.status_code == 200
        assert f"••••{secret[-4:]}" in listed.text and secret not in listed.text
    with duckdb.connect(store.db_path) as con:
        row = con.execute(f"SELECT token_ciphertext FROM {MCP_TOKEN_TABLE} WHERE role='operator'").fetchone()
    assert row and row[0].startswith("enc:v1:") and secret not in row[0]


def test_stdio_thin_proxy_forwards_jsonrpc_without_opening_duckdb():
    from ad_growth import mcp_proxy

    class FakeResponse:
        status_code = 200
        content = b"{}"
        def raise_for_status(self): pass
        def json(self): return {"jsonrpc": "2.0", "id": 1, "result": {"ok": True}}

    class FakeClient:
        def __init__(self): self.calls = []
        def post(self, url, json=None, headers=None):
            self.calls.append({"url": url, "json": json, "headers": headers})
            return FakeResponse()

    fake = FakeClient()
    status, payload = mcp_proxy.post_jsonrpc(rpc("initialize"), remote_url="https://aigc.sagegogo.com/mcp", token="tok", toolsets="core,meta_ops", client=fake)
    assert status == 200 and payload["result"]["ok"] is True
    assert fake.calls[0]["headers"]["Authorization"] == "Bearer tok"
    assert fake.calls[0]["headers"]["X-MCP-Toolsets"] == "core,meta_ops"
    import ast
    source = (REPO_ROOT / "ad_growth" / "mcp_proxy.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    assert not any("duckdb" in name.lower() or "storage" in name.lower() for name in imports)


def test_daily_patrol_supports_entry_c_radar_and_purges_expired_md_cache(tmp_path, monkeypatch):
    store = AdGrowthStore(str(tmp_path / "patrol-v47.duckdb"))
    monkeypatch.setenv("DATA_HUB_CACHE_DIR", str(tmp_path / "md_cache"))
    import ad_growth.live_radar as live_radar
    monkeypatch.setattr(live_radar, "resolve_secret", lambda _store, _key: "")
    cached = hub.cache_put(store, "social_video_voc:test:NA", "old markdown", "replay_social")
    with duckdb.connect(store.db_path) as con:
        con.execute(f"UPDATE {hub.CACHE_TABLE} SET created_at='2020-01-01T00:00:00+00:00' WHERE cache_key=?", [cached["cache_key"]])
    assert Path(cached["md_path"]).exists()
    result = asyncio.run(daily_patrol.run_daily_patrol(
        source="entry_c_radar", source_target="eufy.com", report_path=str(tmp_path / "patrol.html"),
        json_summary_out=str(tmp_path / "summary.json"), dry_run=True, skip_notify=True, store=store,
    ))
    assert result["status"] == "ok"
    assert result["expired_md_cache_purged"] == 1
    assert not Path(cached["md_path"]).exists()
    html = Path(result["report_export"]["file_path"]).read_text(encoding="utf-8")
    assert "跨域战略冲突仲裁" in html and "待回滚账本" in html and "geo-DiD" in html


def test_tools_page_mcp_configurator_manifest_and_host_snippets():
    manifest = build_public_manifest()
    assert manifest["tool_count"] == 60
    assert set(manifest["hosts"]) == {"sage", "lobsterai", "cursor", "claude_code"}
    assert manifest["hosts"]["cursor"]["mcp_json"]["mcpServers"]["ad-growth"]["url"] == "https://aigc.sagegogo.com/mcp"
    html = (REPO_ROOT / "static" / "tools.html").read_text(encoding="utf-8")
    js = (REPO_ROOT / "static" / "mcp_hub.js").read_text(encoding="utf-8")
    assert 'id="mcp-hub-card"' in html and '/static/mcp_hub.js' in html
    assert "testMcpHandshake" in js and "saveMcpRoleToken" in js and "X-MCP-Toolsets" in js


def test_env_examples_and_readme_consistency():
    dev = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    prod = (REPO_ROOT / ".env.prod.example").read_text(encoding="utf-8")
    for text in (dev, prod):
        for key in ("MONID_API_KEY", "SCRAPECREATORS_API_KEY", "MCP_OPERATOR_TOKEN", "MCP_ADMIN_TOKEN", "MCP_GUEST_TOKEN"):
            assert key in text
        assert "sk-live" not in text and "mn_live" not in text
    def env_keys(text: str) -> set[str]:
        return {line.split("=", 1)[0].strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#") and "=" in line}
    assert env_keys(dev) == env_keys(prod)
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "60 tools" in readme and "https://aigc.sagegogo.com/mcp" in readme
    assert "exactly 43 MCP tools" not in readme and "exactly 48" not in readme
    assert "ad.sagegogo.com/mcp/" in readme


def test_kander_slimmed_mcp_server_and_impeccable_zero_regression():
    def lines(path): return len((REPO_ROOT / path).read_text(encoding="utf-8").splitlines())
    assert lines("mcp_server.py") <= 200
    assert lines("app.py") < 960
    new_files = [
        "ad_growth/mcp_catalog_meta.py", "ad_growth/mcp_core_ops_tools.py", "ad_growth/mcp_intel_admin_tools.py",
        "ad_growth/mcp_http_router.py", "ad_growth/mcp_auth.py", "ad_growth/mcp_jobs.py", "ad_growth/mcp_proxy.py",
        "ad_growth/mcp_catalog_bindings.py", "static/mcp_hub.js", "docs/MCP_STANDARD_v1.md", "tests/test_step21_v47_mcp_standard.py",
    ]
    assert all(lines(path) <= 370 for path in new_files)
    index = (REPO_ROOT / "static" / "index.html").read_text(encoding="utf-8")
    assert index.count('<button class="nav-link') == 5
    assert "48 个 MCP 工具" not in index
    hub_js = (REPO_ROOT / "static" / "mcp_hub.js").read_text(encoding="utf-8")
    hub_html = (REPO_ROOT / "static" / "tools.html").read_text(encoding="utf-8")
    for text in (hub_js, hub_html):
        assert "linear-gradient" not in text and "radial-gradient" not in text and "border-left" not in text
        assert not re.search(r"font-size\s*:\s*(?:[0-9]|1[01])(?:\.\d+)?px", text)
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'ad-growth-mcp = "mcp_server:main"' in pyproject
    assert 'ad-growth-mcp-proxy = "ad_growth.mcp_proxy:main"' in pyproject
    assert 'packages = ["ad_growth"]' in pyproject and 'py-modules = ["mcp_server"]' in pyproject
    cmdk = (REPO_ROOT / "static" / "cmdk.js").read_text(encoding="utf-8")
    assert "打开 MCP 岗位分包与 Sage/LobsterAI 接入器" in cmdk


def test_core_csv_tools_accept_inline_csv_text(tmp_path, monkeypatch):
    store = AdGrowthStore(str(tmp_path / "inline-csv.duckdb"))
    monkeypatch.setattr(mcp_server, "store", store)
    meta_csv = (DATA / "sample_meta_ads_manager_en.csv").read_text(encoding="utf-8-sig")
    imported = json.loads(mcp_server.import_meta_ads_manager_csv(csv_text=meta_csv))
    assert imported["import_report"]["data_source_mode"] == "mcp_csv_text"
    assert imported["import_report"]["unique_ads_loaded"] > 0
    orders_csv = (DATA / "sample_shopify_orders_healthy.csv").read_text(encoding="utf-8-sig")
    reconciled = json.loads(mcp_server.reconcile_third_party_orders_csv(csv_text=orders_csv))
    assert reconciled["status"] == "reconciled"
    geo_csv = (DATA / "sample_geo_did_experiment.csv").read_text(encoding="utf-8-sig")
    geo = json.loads(mcp_server.evaluate_geo_did_incrementality_csv(csv_text=geo_csv))
    assert geo["status"] == "ok" and geo["data_source_mode"] == "mcp_csv_text"
    audience_csv = (DATA / "sample_t4_audience_packs.csv").read_text(encoding="utf-8-sig")
    fraud_csv = (DATA / "sample_click_fraud_hourly.csv").read_text(encoding="utf-8-sig")
    defense = json.loads(mcp_server.audit_t4_audience_freshness_and_click_fraud(audience_csv_text=audience_csv, fraud_csv_text=fraud_csv))
    assert defense["csv_input_mode"] == "mcp_csv_text"


def test_mcp_heavy_tool_bounded_sync_handoff_and_long_poll_completion():
    registry = get_job_registry()
    asyncio.run(registry.reset())
    tool = mcp_server.mcp._tool_manager._tools["export_weekly_executive_snapshot"]
    original = tool.fn
    def fast_export(output_path: str = "", daily_budget_usd: float = 1500.0, focus_sku: str = "M5", focus_channel: str = "tiktok_shop", report_title: str = "x") -> str:
        return '{"status":"fast_done"}'
    def slow_export(output_path: str = "", daily_budget_usd: float = 1500.0, focus_sku: str = "M5", focus_channel: str = "tiktok_shop", report_title: str = "x") -> str:
        time.sleep(0.2)
        return '{"status":"slow_done"}'
    try:
        with TestClient(app_module.app) as client:
            tool.fn = fast_export
            fast = client.post("/mcp", json=call_tool("export_weekly_executive_snapshot"))
            assert fast.json()["result"]["isError"] is False
            assert tool_text(fast) == '{"status":"fast_done"}'
            tool.fn = slow_export
            headers = {"X-MCP-Wait-Budget-Sec": "0.05"}
            accepted = client.post("/mcp", json=call_tool("export_weekly_executive_snapshot"), headers=headers)
            envelope = json.loads(tool_text(accepted))
            assert envelope["status"] == "ACCEPTED_ASYNC_RUNNING"
            assert envelope["job_id"].startswith("job_")
            status_call = call_tool("get_mcp_job_status", {"job_id": envelope["job_id"], "wait_up_to_sec": 2.0}, 9)
            completed = client.post("/mcp", json=status_call)
            payload = json.loads(tool_text(completed))
            assert payload["status"] == "COMPLETED"
            assert payload["result"] == '{"status":"slow_done"}'
            status_tool = mcp_server.mcp._tool_manager._tools["get_mcp_job_status"]
            assert status_tool.annotations.readOnlyHint is True
    finally:
        tool.fn = original
        asyncio.run(registry.reset())


def test_mcp_async_job_cancellation_role_isolation_and_queue_cap(mcp_auth_env):
    registry = get_job_registry()
    asyncio.run(registry.reset())
    tool = mcp_server.mcp._tool_manager._tools["export_weekly_executive_snapshot"]
    original = tool.fn
    import threading
    released = threading.Event()
    def slow_export(output_path: str = "", daily_budget_usd: float = 1500.0, focus_sku: str = "M5", focus_channel: str = "tiktok_shop", report_title: str = "x") -> str:
        assert released.wait(30), 'test did not release queued jobs'
        return '{"status":"slow_done"}'
    tool.fn = slow_export
    try:
        with TestClient(app_module.app) as client:
            operator = {"Authorization": "Bearer " + TOKENS["operator"], "X-MCP-Prefer-Async": "true"}
            guest = {"Authorization": "Bearer " + TOKENS["guest"]}
            job_ids = []
            for idx in range(4):
                resp = client.post("/mcp", json=call_tool("export_weekly_executive_snapshot", req_id=idx), headers=operator)
                job_ids.append(json.loads(tool_text(resp))["job_id"])
            fifth = client.post("/mcp", json=call_tool("export_weekly_executive_snapshot", req_id=8), headers=operator)
            assert "ERR_MCP_JOB_QUEUE_FULL" in tool_text(fifth)
            guest_read = client.post("/mcp", json=call_tool("get_mcp_job_status", {"job_id": job_ids[0], "wait_up_to_sec": 0}, 9), headers=guest)
            assert "ERR_MCP_FORBIDDEN_ROLE" in tool_text(guest_read)
            guest_cancel = client.post("/mcp", json=call_tool("cancel_mcp_job", {"job_id": job_ids[0]}, 10), headers=guest)
            assert guest_cancel.json()["result"]["isError"] is True
            assert "ERR_MCP_FORBIDDEN_ROLE" in tool_text(guest_cancel)
            op_cancel = client.post("/mcp", json=call_tool("cancel_mcp_job", {"job_id": job_ids[0]}, 11), headers=operator)
            assert op_cancel.json()["result"]["isError"] is False
            assert json.loads(tool_text(op_cancel))["status"] == "CANCELLED"
            released.set()
    finally:
        released.set()
        tool.fn = original
        asyncio.run(registry.reset())
