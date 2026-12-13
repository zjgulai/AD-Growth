"""
Step 14 / v4.0-prod production security contract tests (AG-414).

Covers: unauthenticated interception, guest write blocking, expired guest rejection,
LFI blocking, SSRF blocking (incl. Tencent metadata 169.254.0.23), sliding-window
rate limiting, /healthz whitelist, RBAC matrix, session token integrity, backward
compatibility with auth disabled, security headers, 5-nav-link UI contract and
container hardening configuration.
"""
import json
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as app_module
from ad_growth.security import (
    SlidingWindowRateLimiter,
    authenticate_user,
    check_route_authorization,
    create_session_token,
    rate_limiter,
    validate_public_http_url,
    verify_session_token,
)
from ad_growth.storage import AdGrowthStore

REPO_ROOT = Path(__file__).resolve().parent.parent

ADMIN = {"username": "rootadmin", "password": "<test-only-admin-password>", "role": "admin", "label": "增长负责人"}
OPERATOR = {"username": "buyer01", "password": "<test-only-operator-password>", "role": "operator", "label": "Meta投手"}
GUEST = {"username": "vipguest", "password": "<test-only-guest-password>", "role": "guest", "label": "精选访客", "expires": "2099-12-31"}
EXPIRED_GUEST = {"username": "oldguest", "password": "<test-only-expired-password>", "role": "guest", "label": "过期访客", "expires": "2020-01-01"}


@pytest.fixture()
def prod_env(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "test-secret-key-32chars-minimum-length!")
    monkeypatch.setenv("AUTH_USERS_JSON", json.dumps([ADMIN, OPERATOR, GUEST, EXPIRED_GUEST]))
    monkeypatch.setenv("COOKIE_SECURE", "false")
    rate_limiter.reset()
    yield
    rate_limiter.reset()


def _login(client: TestClient, username: str, password: str):
    return client.post("/api/auth/login", json={"username": username, "password": password})


# 1. Unauthenticated interception: API 401 + page 302, /healthz whitelisted
def test_unauthenticated_interception_and_healthz_whitelist(prod_env):
    with TestClient(app_module.app) as client:
        resp = client.get("/api/runtime-config")
        assert resp.status_code == 401
        assert resp.json()["error"] == "Authentication required"

        page = client.get("/", follow_redirects=False)
        assert page.status_code == 302
        assert page.headers["location"] == "/login"

        healthz = client.get("/healthz")
        assert healthz.status_code == 200
        assert healthz.json()["status"] == "ok"
        assert healthz.json()["auth_enabled"] is True

        login_page = client.get("/login")
        assert login_page.status_code == 200
        assert "PRIVATE WORKSPACE" in login_page.text


# 2. Guest hard-blocked on all write endpoints but free to read & compute
def test_guest_write_blocking_and_read_freedom(prod_env):
    with TestClient(app_module.app) as client:
        assert _login(client, GUEST["username"], GUEST["password"]).status_code == 200

        assert client.get("/api/runtime-config").status_code == 200

        for path in ("/api/upload-meta-csv", "/api/upload-csv", "/api/run-entry-b", "/api/inspect-media"):
            resp = client.post(path)
            assert resp.status_code == 403, f"{path} should be 403 for guest"

        resp = client.put("/api/runtime-config", json={"params": {}})
        assert resp.status_code == 403
        resp = client.post("/api/push-alert")
        assert resp.status_code == 403


# 3. Operator can upload/compute but cannot touch global redlines or push alerts
def test_operator_rbac_matrix(prod_env):
    with TestClient(app_module.app) as client:
        assert _login(client, OPERATOR["username"], OPERATOR["password"]).status_code == 200

        assert check_route_authorization("POST", "/api/upload-meta-csv", "operator") is True
        assert check_route_authorization("PUT", "/api/runtime-config", "operator") is False
        assert check_route_authorization("POST", "/api/runtime-config/reset", "operator") is False
        assert check_route_authorization("POST", "/api/push-alert", "operator") is False
        assert check_route_authorization("POST", "/api/propose-kb-card", "operator") is False
        assert check_route_authorization("GET", "/api/runtime-config", "guest") is True
        assert check_route_authorization("POST", "/api/v3-diagnose", "guest") is True
        assert check_route_authorization("DELETE", "/api/runtime-config/presets/x", "admin") is True

        resp = client.put("/api/runtime-config", json={"params": {}})
        assert resp.status_code == 403


# 4. Expired guest accounts fail authentication entirely
def test_expired_guest_rejected(prod_env):
    assert authenticate_user(EXPIRED_GUEST["username"], EXPIRED_GUEST["password"]) is None
    assert authenticate_user(GUEST["username"], GUEST["password"]) is not None
    assert authenticate_user(GUEST["username"], "wrong-password") is None
    with TestClient(app_module.app) as client:
        resp = _login(client, EXPIRED_GUEST["username"], EXPIRED_GUEST["password"])
        assert resp.status_code == 401
        assert "过期" in resp.json()["error"]


# 5. LFI blocking: local file paths rejected with 400 in production mode
def test_lfi_blocking_on_inspect_media(prod_env):
    with TestClient(app_module.app) as client:
        assert _login(client, ADMIN["username"], ADMIN["password"]).status_code == 200
        for evil_path in ("/etc/passwd", "../.env", "data/ad_growth.duckdb", "file:///etc/passwd"):
            resp = client.post("/api/inspect-media", json={"media_url": evil_path, "media_type": "video"})
            assert resp.status_code == 400, f"{evil_path} must be blocked with 400"
            assert "error" in resp.json()


# 6. SSRF blocking: metadata IPs, loopback, private ranges, non-http schemes
def test_ssrf_guard_blocks_metadata_and_private_ips():
    for evil_url in (
        "http://169.254.0.23/latest/meta-data/",
        "http://169.254.169.254/latest/meta-data/",
        "http://100.100.100.200/latest/meta-data/",
        "http://127.0.0.1:8000/api/runtime-config",
        "http://localhost/admin",
        "http://10.0.0.5/internal",
        "http://192.168.1.1/router",
        "http://metadata.tencentyun.com/",
        "http://metadata.google.internal/",
        "http://service.internal/secret",
        "file:///etc/passwd",
        "ftp://example.com/x",
    ):
        with pytest.raises(ValueError):
            validate_public_http_url(evil_url)


# 7. SSRF DNS rebinding: any private resolution of a public-looking domain is rejected
def test_ssrf_dns_rebinding_rejected(monkeypatch):
    import socket as socket_mod

    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [(socket_mod.AF_INET, socket_mod.SOCK_STREAM, 6, "", ("10.1.2.3", port))]

    monkeypatch.setattr("ad_growth.security.socket.getaddrinfo", fake_getaddrinfo)
    with pytest.raises(ValueError):
        validate_public_http_url("http://evil-rebind.example.com/pixel.mp4")


# 8. inspect-media SSRF end-to-end: metadata URL returns 400 even for admin
def test_inspect_media_ssrf_end_to_end(prod_env):
    with TestClient(app_module.app) as client:
        assert _login(client, ADMIN["username"], ADMIN["password"]).status_code == 200
        resp = client.post("/api/inspect-media", json={"media_url": "http://169.254.0.23/latest/meta-data/"})
        assert resp.status_code == 400
        assert "error" in resp.json()


# 9. Rate limiting: login brute-force 5/min, heavy endpoints 12/min
def test_rate_limiting_login_and_heavy_routes(prod_env):
    with TestClient(app_module.app) as client:
        for attempt in range(5):
            resp = client.post("/api/auth/login", json={"username": "rootadmin", "password": "bad"})
            assert resp.status_code == 401, f"attempt {attempt + 1} should be 401"
        resp = client.post("/api/auth/login", json={"username": "rootadmin", "password": "bad"})
        assert resp.status_code == 429

    rate_limiter.reset()

    limiter = SlidingWindowRateLimiter()
    assert all(limiter.allow("k", max_requests=3, window_sec=60) for _ in range(3))
    assert limiter.allow("k", max_requests=3, window_sec=60) is False
    assert limiter.allow("other-key", max_requests=3, window_sec=60) is True

    with TestClient(app_module.app) as client:
        assert _login(client, ADMIN["username"], ADMIN["password"]).status_code == 200
        heavy_hits = [
            client.post("/api/inspect-media", json={"media_url": "https://cdn.example.com/v.mp4"})
            for _ in range(12)
        ]
        assert all(r.status_code != 429 for r in heavy_hits)
        resp = client.post("/api/inspect-media", json={"media_url": "https://cdn.example.com/v.mp4"})
        assert resp.status_code == 429


# 10. Session token HMAC integrity + expiry + backward compatibility when auth disabled
def test_session_token_integrity_and_local_dev_compat(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SESSION_SECRET", "test-secret-key-32chars-minimum-length!")
    user = {"username": "rootadmin", "role": "admin", "label": "增长负责人"}
    token = create_session_token(user)
    assert verify_session_token(token)["username"] == "rootadmin"

    tampered = token[:-1] + ("0" if token[-1] != "0" else "1")
    assert verify_session_token(tampered) is None
    assert verify_session_token("garbage") is None
    assert verify_session_token("") is None

    expired = create_session_token(user, ttl_hours=0)
    import time as time_mod
    orig = time_mod.time
    monkeypatch.setattr("ad_growth.security.time.time", lambda: orig() + 7200)
    assert verify_session_token(expired) is None
    monkeypatch.undo()

    monkeypatch.setenv("AUTH_ENABLED", "false")
    from ad_growth.security import get_current_user

    class FakeRequest:
        cookies = {}

    dev_user = get_current_user(FakeRequest())
    assert dev_user["role"] == "admin"
    assert dev_user["username"] == "local-admin"


# 11. Security headers on all responses + cookie flags on login
def test_security_headers_and_cookie_flags(prod_env):
    with TestClient(app_module.app) as client:
        resp = client.get("/healthz")
        assert resp.headers["X-Content-Type-Options"] == "nosniff"
        assert resp.headers["X-Frame-Options"] == "DENY"
        assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"

        login = _login(client, ADMIN["username"], ADMIN["password"])
        assert login.status_code == 200
        cookie_header = login.headers.get("set-cookie", "")
        assert "ad_growth_session=" in cookie_header
        assert "HttpOnly" in cookie_header
        assert "samesite=lax" in cookie_header.lower()

        me = client.get("/api/auth/me")
        assert me.status_code == 200
        assert me.json()["user"]["role"] == "admin"

        logout = client.post("/api/auth/logout")
        assert logout.status_code == 200


# 12. Concurrent DuckDB writers serialized by shared re-entrant lock
def test_duckdb_concurrent_write_lock(tmp_path):
    store = AdGrowthStore(db_path=str(tmp_path / "lock_test.duckdb"))
    errors: list[Exception] = []

    def writer(idx: int) -> None:
        try:
            for n in range(15):
                store.save_l0_reconciliation({"writer": idx, "seq": n})
        except Exception as exc:  # pragma: no cover - failure path
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(i,)) for i in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    final = store.load_l0_reconciliation()
    assert final is not None and "writer" in final


# 13. Visual/nav contract: exactly 5 nav-link, auth chrome only in nav-right, zero gradients
def test_nav_contract_and_login_design_tokens():
    index_html = (REPO_ROOT / "static" / "index.html").read_text(encoding="utf-8")
    import re as re_mod

    nav_link_buttons = re_mod.findall(r'class="nav-link[\s"]', index_html)
    assert len(nav_link_buttons) == 5
    assert 'id="nav-user-badge"' in index_html
    assert 'id="nav-logout-btn"' in index_html

    login_html = (REPO_ROOT / "static" / "login.html").read_text(encoding="utf-8")
    assert "linear-gradient" not in login_html
    assert "radial-gradient" not in login_html
    assert "PRIVATE WORKSPACE" in login_html
    assert "9999px" in login_html
    assert "outline-offset: 2px" in login_html
    assert 'localStorage.getItem("ad_growth_theme")' in login_html

    warroom_js = (REPO_ROOT / "static" / "warroom.js").read_text(encoding="utf-8")
    assert "/api/auth/me" in warroom_js
    assert "applyGuestWriteGuards" in warroom_js


# 14. Container hardening contract: single worker, non-root, ffmpeg, SSE-friendly proxy
def test_container_hardening_contract():
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert '"--workers", "1"' in dockerfile, "ADR-008: uvicorn must be hard-coded to a single worker"
    assert "ffmpeg" in dockerfile
    assert "USER adgrowth" in dockerfile
    assert "/healthz" in dockerfile

    compose = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "runtime_data" in compose
    assert "AUTH_ENABLED=true" in compose
    assert "ALLOW_LOCAL_MEDIA_PATH=false" in compose

    caddyfile = (REPO_ROOT / "Caddyfile").read_text(encoding="utf-8")
    assert "flush_interval -1" in caddyfile

    env_example = (REPO_ROOT / ".env.prod.example").read_text(encoding="utf-8")
    assert "AUTH_ENABLED=true" in env_example
    assert "SESSION_SECRET" in env_example
    assert "AUTH_USERS_JSON" in env_example

    dockerignore = (REPO_ROOT / ".dockerignore").read_text(encoding="utf-8")
    assert ".git" in dockerignore
    assert "__pycache__" in dockerignore
