"""Step 22 / v4.8 MCP/HTTP boundary, SSRF transport, static-contract, and numeric-coercion security tests."""
import asyncio, hashlib, json, urllib.parse
from pathlib import Path
import pytest
from ad_growth import data_router as dr, data_hub_store as hub, provider_clients as pc
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def store(tmp_path):
    return AdGrowthStore(str(tmp_path / "v48.duckdb"))



def test_mcp_dynamic_role_fails_closed_for_malformed_competitor_scan_cost():
    from ad_growth.mcp_http_router import _dynamic_required_role

    assert _dynamic_required_role("analyze_competitor_affiliate_landscape", {"max_cost_usd": "not-a-number"}) == "operator"
    assert _dynamic_required_role("analyze_competitor_affiliate_landscape", {"max_cost_usd": ""}) == "operator"
    assert _dynamic_required_role("analyze_competitor_affiliate_landscape", {"max_cost_usd": None}) == "operator"
    assert _dynamic_required_role("analyze_competitor_affiliate_landscape", {"max_cost_usd": float("nan")}) == "operator"
    assert _dynamic_required_role("analyze_competitor_affiliate_landscape", {"max_cost_usd": 0.0}) == "guest"


def test_mcp_competitor_negative_or_nan_cost_is_not_misread_as_pure_summary():
    from ad_growth.mcp_http_router import _dynamic_required_role
    from ad_growth.brand_aff_mcp_tools import register_brand_aff_mcp_tools

    assert _dynamic_required_role("analyze_competitor_affiliate_landscape", {"max_cost_usd": -0.1}) == "operator"

    class FakeMcp:
        def tool(self):
            return lambda fn: fn

    tools = register_brand_aff_mcp_tools(FakeMcp(), store=None)
    payload = json.loads(tools["analyze_competitor_affiliate_landscape"](max_cost_usd=-0.1))
    assert payload["status"] == "error"
    assert "max_cost_usd" in payload["error"]


def test_safe_fetch_bytes_uses_dns_pinned_transport_no_env_proxy_and_cookie_isolation(monkeypatch):
    from ad_growth import security

    monkeypatch.setattr(security, "validated_public_ip_pins", lambda url: ((urllib.parse.urlsplit(url).hostname or ""), ["93.184.216.34"]))
    created = []

    class FakeCookies:
        def __init__(self):
            self.clear_calls = 0
        def clear(self):
            self.clear_calls += 1

    class FakeResponse:
        status_code = 200
        headers = {"content-type": "text/plain", "set-cookie": "redirect-tracking=1"}
        def raise_for_status(self):
            return None
        async def aiter_bytes(self, chunk_size=65536):
            yield b"ok"

    class FakeStream:
        async def __aenter__(self):
            return FakeResponse()
        async def __aexit__(self, *args):
            return False

    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.kwargs = kwargs
            self.cookies = FakeCookies()
            created.append(self)
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        def stream(self, method, url, headers=None, json=None):
            return FakeStream()

    monkeypatch.setattr(security.httpx, "AsyncClient", FakeClient)
    body, content_type = asyncio.run(security.safe_fetch_bytes("https://provider.example/data"))
    assert body == b"ok" and content_type == "text/plain"
    assert created[0].kwargs["trust_env"] is False
    assert created[0].kwargs["follow_redirects"] is False
    assert created[0].kwargs["transport"].backend._pins["provider.example"] == "93.184.216.34"
    assert created[0].cookies.clear_calls == 1


def test_safe_fetch_bytes_reports_exact_bytes_when_stream_body_exceeds_cap(monkeypatch):
    """LP 上限 262144 经整除会渲染成 "(0MB)"，本轮排障时被误读成限额为 0；锁死精确字节。"""
    from ad_growth import security

    monkeypatch.setattr(security, "validated_public_ip_pins", lambda url: ((urllib.parse.urlsplit(url).hostname or ""), ["93.184.216.34"]))

    class FakeResponse:
        status_code = 200
        headers = {"content-type": "text/html"}
        def raise_for_status(self):
            return None
        async def aiter_bytes(self, chunk_size=65536):
            for _ in range(8):
                yield b"x" * 65536

    class FakeStream:
        async def __aenter__(self):
            return FakeResponse()
        async def __aexit__(self, *args):
            return False

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        def stream(self, method, url, headers=None, json=None):
            return FakeStream()

    monkeypatch.setattr(security.httpx, "AsyncClient", FakeClient)
    with pytest.raises(ValueError) as caught:
        asyncio.run(security.safe_fetch_bytes("https://provider.example/lp", max_bytes=262144))
    message = str(caught.value)
    # 上限只由流式累计触发（响应无 content-length 预判），因此已读字节是第 5 个 chunk 的 327680
    assert "已读 327680 字节" in message and "上限 262144 字节" in message
    assert "0MB" not in message


def test_public_url_guard_rejects_userinfo_credentials():
    from ad_growth.security import validate_public_http_url

    with pytest.raises(ValueError, match="userinfo"):
        validate_public_http_url("https://user:password@example.com/tracked")


def test_static_unwrap_discards_nested_urls_over_16kb_instead_of_carrying_unbounded_evidence():
    from ad_growth.redirect_uncloaker import MAX_UNCLOAK_URL_BYTES, static_unwrap_url

    oversized = "https://example.com/" + "x" * MAX_UNCLOAK_URL_BYTES
    wrapped = "https://tracker.example/go?url=" + urllib.parse.quote(oversized, safe="")
    assert static_unwrap_url(wrapped) == []


def test_v48_scoped_css_neutralizes_warning_stripes_without_border_left_pattern():
    css = (REPO_ROOT / "static/warroom.css").read_text(encoding="utf-8")
    scoped = css[css.index("/* v4.8 Brand/Aff operate panels"):]
    assert "border-left" not in scoped
    assert "gradient" not in scoped


def test_v48_http_numeric_contract_rejects_bool_before_pydantic_coercion(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import app as app_module
    from ad_growth.storage import AdGrowthStore

    monkeypatch.setattr(app_module, "store", AdGrowthStore(str(tmp_path / "v48-http-bool.duckdb")))
    with TestClient(app_module.app) as client:
        brand = client.post("/api/v4/brand-guard/scan", json={"provider": "replay", "max_cost_usd": True})
        comp = client.post("/api/v4/competitor-aff/scan", json={"max_cost_usd": True, "include_monid_zero_cost": False, "include_serp": False, "refresh": True})
        poach = client.post("/api/v4/competitor-aff/poach-brief", json={"competitor": "Eufy", "comp_comm_pct": True})
        poach_rank = client.post("/api/v4/competitor-aff/poach-brief", json={"competitor": "Eufy", "rank_position_in_article": True})
        uncloak = client.post("/api/v4/brand-guard/uncloak", json={"url": "https://example.com/ad", "max_hops": True})
    assert brand.status_code == 422
    assert comp.status_code == 422
    assert poach.status_code == 422
    assert poach_rank.status_code == 422
    assert uncloak.status_code == 422


def test_data_hub_http_numeric_contract_rejects_bool_before_pydantic_coercion(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import app as app_module
    from ad_growth.storage import AdGrowthStore

    monkeypatch.setattr(app_module, "store", AdGrowthStore(str(tmp_path / "v48-data-hub-bool.duckdb")))
    with TestClient(app_module.app) as client:
        run = client.post("/api/v4/data-hub/run", json={"scenario": "serp_seo_geo", "target_query": "momcozy", "max_cost_usd": True, "planned_calls": 1})
        calls = client.post("/api/v4/data-hub/run", json={"scenario": "serp_seo_geo", "target_query": "momcozy", "planned_calls": True})
        inspect = client.post("/api/v4/data-hub/inspect", json={"connector_id": "litescrape_serp", "planned_calls": True})
    assert run.status_code == 422
    assert calls.status_code == 422
    assert inspect.status_code == 422


def test_safe_fetch_bytes_blocks_oversized_redirect_location_before_next_request(monkeypatch):
    from ad_growth import security

    monkeypatch.setattr(security, "validated_public_ip_pins", lambda url: ((urllib.parse.urlsplit(url).hostname or ""), ["93.184.216.34"]))
    long_location = "https://provider.example/" + "x" * 17000
    requested = []

    class FakeResponse:
        def __init__(self, status_code, headers):
            self.status_code = status_code
            self.headers = headers
        def raise_for_status(self):
            return None
        async def aiter_bytes(self, chunk_size=65536):
            yield b"ok"

    class FakeStream:
        def __init__(self, response):
            self.response = response
        async def __aenter__(self):
            return self.response
        async def __aexit__(self, *args):
            return False

    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.cookies = None
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        def stream(self, method, url, headers=None, json=None):
            requested.append(url)
            response = FakeResponse(302, {"location": long_location}) if len(requested) == 1 else FakeResponse(200, {"content-type": "text/plain"})
            return FakeStream(response)

    monkeypatch.setattr(security.httpx, "AsyncClient", FakeClient)
    with pytest.raises(ValueError, match="redirect location exceeds"):
        asyncio.run(security.safe_fetch_bytes("https://provider.example/start"))
    assert requested == ["https://provider.example/start"]


def test_safe_fetch_bytes_rejects_oversized_initial_url_before_dns_or_transport(monkeypatch):
    import socket
    from ad_growth import security

    def forbidden_dns(*args, **kwargs):
        raise AssertionError("oversized URL must be rejected before DNS resolution")

    monkeypatch.setattr(socket, "getaddrinfo", forbidden_dns)
    with pytest.raises(ValueError, match="initial url exceeds"):
        asyncio.run(security.safe_fetch_bytes("https://provider.example/" + "x" * 17000))


def test_poach_planner_rejects_oversized_attacker_controlled_text_fields():
    from ad_growth.competitor_affiliate_intel import plan_momcozy_affiliate_poaching_counter_offer

    with pytest.raises(ValueError, match="publisher_name"):
        plan_momcozy_affiliate_poaching_counter_offer(publisher_name="x" * 241)
    with pytest.raises(ValueError, match="publisher_domain_or_channel"):
        plan_momcozy_affiliate_poaching_counter_offer(publisher_domain_or_channel="x" * 254)
    with pytest.raises(ValueError, match="competitor"):
        plan_momcozy_affiliate_poaching_counter_offer(competitor="x" * 121)
    with pytest.raises(ValueError, match="promo_code"):
        plan_momcozy_affiliate_poaching_counter_offer(promo_code="x" * 81)


def test_mcp_poach_batch_enforces_cumulative_output_budget(monkeypatch):
    import ad_growth.brand_aff_mcp_tools as tools_module

    class FakeMcp:
        def tool(self):
            return lambda fn: fn

    monkeypatch.setattr(tools_module, "_plan_offer", lambda **kwargs: {"status": "OK", "padding": "x" * 600_000})
    csv_text = "competitor,publisher_name\nEufy,one\nEufy,two\n"
    payload = json.loads(tools_module.register_brand_aff_mcp_tools(FakeMcp(), store=None)["plan_momcozy_affiliate_poaching_counter_offer"](csv_text=csv_text))
    assert payload["status"] == "error"
    assert "output budget" in payload["error"]


def test_mcp_transport_rejects_oversized_body_batch_and_response(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import app as app_module
    import ad_growth.mcp_http_router as mcp_http_router
    from ad_growth.storage import AdGrowthStore

    monkeypatch.setattr(app_module, "store", AdGrowthStore(str(tmp_path / "v48-mcp-caps.duckdb")))
    monkeypatch.setattr(mcp_http_router, "MAX_MCP_REQUEST_BODY_BYTES", 1024)
    monkeypatch.setattr(mcp_http_router, "MAX_MCP_RESPONSE_BYTES", 256)
    with TestClient(app_module.app) as client:
        too_large_body = client.post("/mcp", content=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {"padding": "x" * 2048}}), headers={"content-type": "application/json"})
        assert too_large_body.status_code == 413
        assert too_large_body.json()["error"]["data"]["error_code"] == "ERR_MCP_BODY_TOO_LARGE"

        monkeypatch.setattr(mcp_http_router, "MAX_MCP_REQUEST_BODY_BYTES", 12 * 1024 * 1024)
        too_many = client.post("/mcp", json=[{"jsonrpc": "2.0", "id": i, "method": "ping", "params": {}} for i in range(17)])
        assert too_many.status_code == 400
        assert too_many.json()["error"]["data"]["error_code"] == "ERR_MCP_BATCH_TOO_LARGE"

        oversized_response = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        assert oversized_response.status_code == 413
        assert oversized_response.json()["error"]["data"]["error_code"] == "ERR_MCP_RESPONSE_TOO_LARGE"


def test_mcp_rpc_calls_are_rate_limited_per_authenticated_principal(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import app as app_module
    import ad_growth.mcp_http_router as mcp_http_router
    from ad_growth.security import rate_limiter
    from ad_growth.storage import AdGrowthStore

    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "v48-session-secret-32chars-minimum!")
    monkeypatch.setenv("MCP_GUEST_TOKEN", "guest-v48-token-001")
    monkeypatch.setattr(app_module, "store", AdGrowthStore(str(tmp_path / "v48-mcp-rate.duckdb")))
    monkeypatch.setattr(mcp_http_router, "MCP_RPC_RATE_LIMIT_PER_MIN", 3)
    rate_limiter.reset()
    try:
        with TestClient(app_module.app) as client:
            headers = {"Authorization": "Bearer guest-v48-token-001"}
            outcomes = [client.post("/mcp", json={"jsonrpc": "2.0", "id": i, "method": "ping", "params": {}}, headers=headers) for i in range(4)]
        assert [item.status_code for item in outcomes] == [200, 200, 200, 429]
        assert outcomes[-1].json()["error"]["data"]["error_code"] == "ERR_MCP_RATE_LIMITED"
    finally:
        rate_limiter.reset()


def test_mcp_poach_batch_rejects_irrelevant_wide_csv_before_parsing():
    import ad_growth.brand_aff_mcp_tools as tools_module

    class FakeMcp:
        def tool(self):
            return lambda fn: fn

    csv_text = "competitor,publisher_name,irrelevant_padding\nEufy,one," + "x" * 300_000 + "\n"
    payload = json.loads(tools_module.register_brand_aff_mcp_tools(FakeMcp(), store=None)["plan_momcozy_affiliate_poaching_counter_offer"](csv_text=csv_text))
    assert payload["status"] == "error"
    assert "256KB" in payload["error"]


def test_mcp_poach_planner_has_stricter_resource_tool_rate_limit(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import app as app_module
    import ad_growth.mcp_http_router as mcp_http_router
    from ad_growth.security import rate_limiter
    from ad_growth.storage import AdGrowthStore

    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "v48-session-secret-32chars-minimum!")
    monkeypatch.setenv("MCP_GUEST_TOKEN", "guest-v48-token-001")
    monkeypatch.setattr(app_module, "store", AdGrowthStore(str(tmp_path / "v48-mcp-tool-rate.duckdb")))
    monkeypatch.setattr(mcp_http_router, "MCP_RESOURCE_TOOL_RATE_LIMIT_PER_MIN", 2)
    rate_limiter.reset()
    try:
        with TestClient(app_module.app) as client:
            headers = {"Authorization": "Bearer guest-v48-token-001"}
            call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "plan_momcozy_affiliate_poaching_counter_offer", "arguments": {"competitor": "Eufy"}}}
            outcomes = [client.post("/mcp", json={**call, "id": i}, headers=headers) for i in range(3)]
        texts = [item.json()["result"]["content"][0]["text"] for item in outcomes]
        assert "\"status\": \"OK\"" in texts[0] and "\"status\": \"OK\"" in texts[1]
        assert "ERR_MCP_RATE_LIMITED" in texts[2]
    finally:
        rate_limiter.reset()

def test_pinned_transport_converts_httpx_request_to_httpcore_request():
    import httpx
    from ad_growth import security

    class FakePool:
        async def aclose(self):
            pass

        async def handle_async_request(self, request):
            assert request.method == b"GET"
            assert request.url.scheme == b"https"
            assert request.url.host == b"api.example.com"
            assert request.url.target == b"/v1/items?x=1"
            assert any(k.lower() == b"x-api-key" and v == b"test-key" for k, v in request.headers)
            async def body():
                yield b'{"ok": true}'
            return type("CoreResponse", (), {"status": 200, "headers": [(b"content-type", b"application/json")], "stream": body(), "extensions": {}})()

    transport = security._PinnedHTTPTransport()
    transport.pool = FakePool()
    request = httpx.Request("GET", "https://api.example.com/v1/items?x=1", headers={"x-api-key": "test-key"})
    response = asyncio.run(transport.handle_async_request(request))
    body = asyncio.run(response.aread())
    assert response.status_code == 200 and body == b'{"ok": true}'
    asyncio.run(transport.aclose())

