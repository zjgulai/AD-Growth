"""Public origin is startup configuration, never inferred from request headers."""
import importlib
import json
import shlex
import socket

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ad_growth import mcp_catalog_meta, mcp_http_router, skill_protocol
from ad_growth.config import Settings, settings
from ad_growth.live_radar_router import build_live_radar_router

DEFAULT_ORIGIN = "https://aigc.sagegogo.com"


@pytest.mark.parametrize("origin,expected", [
    (DEFAULT_ORIGIN, DEFAULT_ORIGIN),
    ("https://know.luteos.com", "https://know.luteos.com"),
    ("HTTPS://KNOW.LUTEOS.COM:08443", "https://know.luteos.com:8443"),
    ("https://example.com:1", "https://example.com:1"),
    ("https://example.com:65535", "https://example.com:65535"),
    ("https://192.0.2.1:443", "https://192.0.2.1:443"),
    ("https://[2001:db8::1]:8443", "https://[2001:db8::1]:8443"),
    ("https://xn--bcher-kva.example", "https://xn--bcher-kva.example"),
])
def test_origin_validates_and_normalizes(origin, expected):
    assert Settings(app_public_origin=origin).app_public_origin == expected


@pytest.mark.parametrize("origin", [
    "", "know.luteos.com", "//know.luteos.com", "http://know.luteos.com",
    "https://", "https:///know.luteos.com", "https://know.luteos.com/",
    "https://know.luteos.com/path", "https://know.luteos.com?",
    "https://know.luteos.com?token=value", "https://know.luteos.com#",
    "https://know.luteos.com#fragment", "https://user@know.luteos.com",
    "https://user:password@know.luteos.com", "https://@know.luteos.com",
    " https://know.luteos.com", "https://know.luteos.com ",
    "\nhttps://know.luteos.com", "https://know.\tluteos.com",
    "https://know.luteos.com\r\nInjected: value", "https://know.luteos.com\x00",
    "https://know.luteos.com\x7f", "https://know.luteos.com\u0085",
    "https://know.luteos.com:0", "https://know.luteos.com:65536",
    "https://know.luteos.com:", "https://know.luteos.com:-1",
    "https://know.luteos.com:+443", "https://know.luteos.com:abc",
    "https://know.luteos.com:４４３", "https://know.luteos.com\\@evil.example",
    "https://know.luteos.com%2f.evil.example", "https://know.luteos.com;id",
    "https://know.luteos.com$(id)", "https://know.luteos.com`id`",
    "https://know.luteos.com'", 'https://know.luteos.com"',
    "https://<script>.example", "https://-bad.example", "https://bad-.example",
    "https://bad..example", "https://bad_host.example",
    "https://" + "a" * 64 + ".example", "https://" + ".".join(["a" * 63] * 4),
    "https://999.999.999.999", "https://[invalid]", "https://[2001:db8:::1]",
    "https://[fe80::1%eth0]", "https://2001:db8::1",
])
def test_origin_rejects_unsafe_or_non_origin_values(origin):
    with pytest.raises(ValueError, match="APP_PUBLIC_ORIGIN"):
        Settings(app_public_origin=origin)


def test_origin_environment_and_default(monkeypatch):
    monkeypatch.delenv("APP_PUBLIC_ORIGIN", raising=False)
    assert Settings().app_public_origin == DEFAULT_ORIGIN
    monkeypatch.setenv("APP_PUBLIC_ORIGIN", "https://know.luteos.com:8443")
    assert Settings().app_public_origin == "https://know.luteos.com:8443"
    monkeypatch.setenv("APP_PUBLIC_ORIGIN", "https://user:password@example.com")
    with pytest.raises(ValueError, match="APP_PUBLIC_ORIGIN") as exc:
        Settings()
    assert "password" not in str(exc.value)


@pytest.fixture(params=[DEFAULT_ORIGIN, "https://know.luteos.com:8443", "https://[2001:db8::1]:8443"])
def configured_origin(request, monkeypatch):
    modules = (mcp_catalog_meta, mcp_http_router, skill_protocol)
    monkeypatch.setattr(settings, "app_public_origin", request.param)
    for module in modules:
        importlib.reload(module)
    try:
        yield request.param
    finally:
        monkeypatch.undo()
        for module in modules:
            importlib.reload(module)


def test_manifest_skill_and_export_share_configured_origin(configured_origin):
    origin = configured_origin
    canonical = origin + "/mcp"
    manifest = mcp_catalog_meta.build_public_manifest()
    skill = skill_protocol.build_skill_manifest()
    assert manifest["canonical_mcp_url"] == canonical
    assert manifest["well_known_url"] == origin + "/.well-known/mcp.json"
    assert manifest["transports"]["streamable_http"] == canonical
    assert shlex.split(manifest["transports"]["stdio_proxy"])[2] == canonical
    assert mcp_catalog_meta.list_toolsets_payload()["canonical_mcp_url"] == canonical
    assert skill["mcp_standard"]["canonical_mcp_url"] == canonical
    assert skill["mcp_standard"]["domain_separation"] == manifest["domain_separation"]
    assert canonical in manifest["domain_separation"]
    assert mcp_catalog_meta.AD_AGENT_KB_MCP_URL == "https://ad.sagegogo.com/mcp/"
    assert mcp_catalog_meta.AD_AGENT_KB_MCP_URL in manifest["domain_separation"]
    hosts = manifest["hosts"]
    for name in ("sage", "lobsterai", "claude_code"):
        assert hosts[name]["streamable_http"]["url"] == canonical
    assert hosts["cursor"]["mcp_json"]["mcpServers"]["ad-growth"]["url"] == canonical
    assert hosts["claude_code"]["mcp_json"]["mcpServers"]["ad-growth"]["args"][1] == canonical
    for name in ("cursor", "lobsterai"):
        assert shlex.split(hosts[name]["stdio_proxy_command"])[2] == canonical
    for command in skill["one_line_connect_commands"].values():
        assert origin + skill_protocol.SKILL_PATH in shlex.split(command)
        if "[" in origin:
            assert f"'{origin}{skill_protocol.SKILL_PATH}'" in command
        assert "<BASE_URL>" not in command
    markdown = skill_protocol.render_skill_md()
    assert canonical in markdown
    assert mcp_catalog_meta.AD_AGENT_KB_MCP_URL in markdown
    bundle = skill_protocol.export_agent_skill_md_bundle(base_url="https://attacker.example")
    assert bundle["base_url"] == origin
    assert bundle["skill_url"] == origin + skill_protocol.SKILL_PATH
    assert bundle["skill_manifest"]["one_line_connect_commands"] == skill["one_line_connect_commands"]
    assert "attacker.example" not in json.dumps(bundle)
    if origin != DEFAULT_ORIGIN:
        assert DEFAULT_ORIGIN not in json.dumps([manifest, skill, bundle, markdown])


def test_discovery_ignores_host_and_forwarded_headers(configured_origin, monkeypatch):
    def deny_network(*args, **kwargs):
        raise AssertionError("public-origin test attempted network access")

    monkeypatch.setattr(socket, "getaddrinfo", deny_network)
    application = FastAPI()
    application.include_router(mcp_http_router.build_mcp_http_router(None, None))
    application.include_router(build_live_radar_router(None))
    headers = {
        "Host": "attacker.example",
        "X-Forwarded-Host": "forwarded-attacker.example",
        "X-Forwarded-Proto": "http",
        "Forwarded": 'host="other-attacker.example";proto=http',
    }
    canonical = configured_origin + "/mcp"
    with TestClient(application, headers=headers) as client:
        for path in ("/mcp", "/api/v4/mcp-manifest", "/.well-known/mcp.json"):
            response = client.get(path)
            assert response.status_code == 200
            assert response.json()["canonical_mcp_url"] == canonical
            assert "attacker.example" not in response.text
        init = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert init.status_code == 200
        assert canonical in init.json()["result"]["instructions"]
        assert "attacker.example" not in init.text
        skill = client.get("/api/v4/skill-manifest")
        assert skill.status_code == 200
        assert skill.json()["mcp_standard"]["canonical_mcp_url"] == canonical
        assert "<BASE_URL>" not in skill.text
        markdown = client.get(skill_protocol.SKILL_PATH)
        assert markdown.status_code == 200
        assert canonical in markdown.text
        assert "attacker.example" not in skill.text + markdown.text
