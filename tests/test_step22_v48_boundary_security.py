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
