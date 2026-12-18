"""
Production Security Layer for AD-Growth v4.1-workbench (Tencent Cloud Docker Ready)
- Zero extra third-party deps (stdlib hmac/hashlib/ipaddress/socket + FastAPI + httpx).
- Private-by-Default HMAC-SHA256 Signed HttpOnly Session Cookie with Admin / Operator / Guest RBAC.
- Time-bounded Guest accounts (auto-expire by YYYY-MM-DD) for invited visitors.
- In-memory sliding-window Rate Limiter (login brute-force & heavy LLM/scrape protection).
- Zero-Trust SSRF Guard blocking private IPs, redirects & Tencent Cloud metadata (169.254.0.23).
"""
from collections import deque
import asyncio
import base64
import datetime as dt
import hashlib
import hmac
import ipaddress
import json
import os
import socket
import threading
import time
import urllib.parse
from typing import Any
import httpcore
import httpx
from fastapi import Request, Response
from httpcore import SOCKET_OPTION, AnyIOBackend, AsyncNetworkStream

SESSION_COOKIE_NAME = "ad_growth_session"
VALID_ROLES = {"admin", "operator", "guest"}

BLOCKED_HOSTS = {
    "localhost",
    "127.0.0.1",
    "::1",
    "0.0.0.0",
    "metadata.google.internal",
    "metadata.tencentyun.com",
    "169.254.169.254",
    "169.254.0.23",
    "100.100.100.200",
}


def is_auth_enabled() -> bool:
    return os.getenv("AUTH_ENABLED", "false").strip().lower() == "true"


def is_local_media_allowed() -> bool:
    # Explicit env var always wins. Unset: fail-closed False when auth is on (production),
    # True when auth is off so local CLI dev & historical tests keep working unchanged.
    raw = os.getenv("ALLOW_LOCAL_MEDIA_PATH", "").strip()
    if raw:
        return raw.lower() == "true"
    return not is_auth_enabled()


def _session_secret() -> bytes:
    secret = os.getenv("SESSION_SECRET", "").strip()
    if not secret or len(secret) < 16:
        if is_auth_enabled():
            raise RuntimeError("AUTH_ENABLED=true requires a strong SESSION_SECRET (>=16 chars) in .env")
        return b"dev-local-only-insecure-secret"
    return secret.encode("utf-8")


def _load_users_registry() -> dict[str, dict[str, Any]]:
    """
    Loads accounts from AUTH_USERS_JSON env var:
    [
      {"username": "admin", "password": "...", "role": "admin", "label": "增长负责人"},
      {"username": "buyer01", "password": "...", "role": "operator", "label": "Meta投手"},
      {"username": "vip-guest", "password": "...", "role": "guest", "label": "精选访客", "expires": "2027-01-31"}
    ]
    Supports either plain password (for quick private setup) or `sha256:<hex>` hash.
    """
    raw = os.getenv("AUTH_USERS_JSON", "").strip()
    if not raw:
        return {}
    try:
        entries = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    registry: dict[str, dict[str, Any]] = {}
    for item in entries:
        uname = str(item.get("username", "")).strip()
        role = str(item.get("role", "guest")).strip().lower()
        if not uname or role not in VALID_ROLES:
            continue
        registry[uname] = {
            "username": uname,
            "password": str(item.get("password", "")),
            "role": role,
            "label": str(item.get("label") or uname),
            "expires": str(item.get("expires") or "").strip(),
        }
    return registry


def _verify_password(provided: str, stored: str) -> bool:
    if stored.startswith("sha256:"):
        digest = hashlib.sha256(provided.encode("utf-8")).hexdigest()
        return hmac.compare_digest(digest, stored[7:].strip().lower())
    return hmac.compare_digest(provided, stored)


def authenticate_user(username: str, password: str) -> dict[str, Any] | None:
    users = _load_users_registry()
    record = users.get(username.strip())
    if not record or not _verify_password(password, record["password"]):
        return None
    if record["expires"]:
        try:
            exp_date = dt.date.fromisoformat(record["expires"][:10])
            if dt.date.today() > exp_date:
                return None
        except ValueError:
            return None
    return {
        "username": record["username"],
        "role": record["role"],
        "label": record["label"],
        "expires": record["expires"],
    }


def create_session_token(user: dict[str, Any], ttl_hours: int = 24 * 7) -> str:
    payload = {
        "u": user["username"],
        "r": user["role"],
        "l": user.get("label", user["username"]),
        "exp": int(time.time()) + ttl_hours * 3600,
    }
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(_session_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_session_token(token: str) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    b64, sig = token.rsplit(".", 1)
    expected = hmac.new(_session_secret(), b64.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        padded = b64 + "=" * (-len(b64) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if int(data.get("exp", 0)) < int(time.time()):
            return None
        if data.get("r") not in VALID_ROLES:
            return None
        return {"username": data["u"], "role": data["r"], "label": data.get("l", data["u"])}
    except Exception:
        return None


def set_session_cookie(response: Response, token: str) -> None:
    secure_cookie = os.getenv("COOKIE_SECURE", "true").strip().lower() == "true"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=secure_cookie,
        max_age=7 * 24 * 3600,
        path="/",
    )


def get_current_user(request: Request) -> dict[str, Any] | None:
    if not is_auth_enabled():
        return {"username": "local-admin", "role": "admin", "label": "Local Dev"}
    token = request.cookies.get(SESSION_COOKIE_NAME, "")
    return verify_session_token(token)


# ==============================================================================
# Route Permission Matrix (Fail-Closed for Public Tencent Cloud Deployment)
# ==============================================================================
ADMIN_ONLY_PREFIXES = (
    ("PUT", "/api/runtime-config"),
    ("POST", "/api/runtime-config/"),
    ("DELETE", "/api/runtime-config/"),
    ("POST", "/api/push-alert"),
    ("POST", "/api/propose-kb-card"),
    ("PUT", "/api/v4/data-hub/policy"),
    ("PUT", "/api/v4/credentials"),
    ("DELETE", "/api/v4/credentials/"),
    ("POST", "/api/v4/credentials/"),
)

OPERATOR_OR_ADMIN_ENDPOINTS = (
    ("POST", "/api/upload-meta-csv"),
    ("POST", "/api/reset-meta-performance"),
    ("POST", "/api/upload-orders-csv"),
    ("POST", "/api/reset-orders-reconciliation"),
    ("POST", "/api/upload-csv"),
    ("POST", "/api/run-seed"),
    ("POST", "/api/run-entry-b"),
    ("POST", "/api/inspect-media"),
    ("POST", "/api/v4/action-logs"),
    ("POST", "/api/v4/t6-upload-csv"),
    ("POST", "/api/v4/t6-reset"),
    ("POST", "/api/v4/amazon-ppc/upload-csv"),
    ("POST", "/api/v4/data-hub/run"),
    ("POST", "/api/v4/data-hub/social-voc-ingest"),
    ("POST", "/api/v4/data-hub/purge-cache"),
    ("POST", "/api/v4/amazon-ppc/reset"),
    ("POST", "/api/v4/creators/upload-csv"),
    ("POST", "/api/v4/creators/reset"),
    ("POST", "/api/v4/sku-health/upload-csv"),
    ("POST", "/api/v4/sku-health/reset"),
    ("POST", "/api/v4/causal/upload-geo-csv"),
    ("POST", "/api/v4/causal/reset"),
    ("POST", "/api/v4/defense/upload-audience-csv"),
    ("POST", "/api/v4/defense/upload-fraud-csv"),
    ("POST", "/api/v4/defense/reset"),
    ("POST", "/api/v4/radar/scan"),
    ("POST", "/api/v4/voc/upload-csv"),
    ("POST", "/api/v4/voc/reset"),
    ("POST", "/api/v4/brand-guard/scan"),
    ("POST", "/api/v4/brand-guard/uncloak"),
    ("POST", "/api/v4/brand-guard/upload-csv"),
    ("POST", "/api/v4/brand-guard/reset"),
    ("POST", "/api/v4/competitor-aff/scan"),
    ("POST", "/api/v4/competitor-aff/upload-csv"),
    ("POST", "/api/v4/competitor-aff/reset"),
    ("POST", "/api/v6/categories"),
    ("PUT", "/api/v6/categories"),
    ("POST", "/api/v6/official-payers"),
    ("PUT", "/api/v6/official-payers"),
    ("DELETE", "/api/v6/official-payers"),
    ("POST", "/api/v6/brand-cases"),
    ("PUT", "/api/v6/brand-cases"),
    ("PATCH", "/api/v6/brand-cases"),
    ("DELETE", "/api/v6/brand-cases"),
    ("POST", "/api/v6/velocity"),
    ("POST", "/api/v6/launch-radar"),
    ("POST", "/api/v6/keyword-pool"),
    ("POST", "/api/v6/strategy-delivery"),
)


def can_persist_compliance_audit(role: str) -> bool:
    """v4.2 audit endpoints are mixed-use: previews are read-only compute, persistence is operator/admin."""
    return role in {"operator", "admin"}


def check_route_authorization(method: str, path: str, role: str) -> bool:
    m = method.upper()
    if role == "admin":
        return True
    for req_m, prefix in ADMIN_ONLY_PREFIXES:
        if m == req_m and path.startswith(prefix):
            return False
    if role == "guest":
        for req_m, exact in OPERATOR_OR_ADMIN_ENDPOINTS:
            if m == req_m and path.startswith(exact):
                return False
    return True


# ==============================================================================
# Thread-Safe Sliding-Window Rate Limiter (Zero External Deps)
# ==============================================================================
class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str, max_requests: int, window_sec: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_sec
        with self._lock:
            q = self._hits.setdefault(key, deque())
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= max_requests:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


def extract_client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "").strip()
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# ==============================================================================
# Zero-Trust SSRF Guard (Blocks Private IPs, Metadata & Unsafe Redirects)
# ==============================================================================
CGNAT_SHARED_ADDRESS_SPACE = ipaddress.ip_network("100.64.0.0/10")
EXPLICITLY_BLOCKED_IPS = {"169.254.0.23", "169.254.169.254", "100.100.100.200"}


def _is_disallowed_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    if isinstance(ip, ipaddress.IPv6Address):
        ip = ip.ipv4_mapped or ip
    if str(ip) in EXPLICITLY_BLOCKED_IPS:
        return True
    return (
        ip in CGNAT_SHARED_ADDRESS_SPACE
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def is_disallowed_ip(ip_str: str) -> bool:
    return _is_disallowed_ip(ip_str)


def _public_http_url_parts(url: str) -> tuple[Any, str, int]:
    parsed = urllib.parse.urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"仅允许 http/https 公网地址，拒绝协议: {parsed.scheme or 'empty'}")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("安全门禁拦截：URL 不得携带 userinfo 凭证")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host in BLOCKED_HOSTS or host.endswith(".internal") or host.endswith(".local"):
        raise ValueError(f"安全门禁拦截受限主机: {host}")
    try:
        if _is_disallowed_ip(host):
            raise ValueError(f"安全门禁拦截内网/保留 IP: {host}")
    except ValueError as exc:
        if "安全门禁" in str(exc):
            raise
    return parsed, host, parsed.port or (443 if parsed.scheme == "https" else 80)


def _resolve_public_ip_pins(host: str, port: int) -> list[str]:
    try:
        addr_infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise ValueError(f"域名解析失败: {host}") from exc
    if not addr_infos:
        raise ValueError(f"域名解析失败: {host}")
    ips: list[str] = []
    for *_unused, sockaddr in addr_infos:
        resolved_ip = str(sockaddr[0])
        if _is_disallowed_ip(resolved_ip):
            raise ValueError(f"SSRF 防护拦截：域名 {host} 解析到受限内网 IP ({resolved_ip})")
        if resolved_ip not in ips:
            ips.append(resolved_ip)
    return ips


def validate_public_http_url(url: str) -> str:
    _parsed, host, port = _public_http_url_parts(url)
    _resolve_public_ip_pins(host, port)
    return url


def validated_public_ip_pins(url: str) -> tuple[str, list[str]]:
    """Validate a URL and atomically return the public IP pins for the actual TCP connect."""
    _parsed, host, port = _public_http_url_parts(url)
    return host, _resolve_public_ip_pins(host, port)


class _PinnedAnyIOBackend(AnyIOBackend):
    """AnyIO backend that connects only to IP addresses already accepted by the SSRF guard."""

    def __init__(self) -> None:
        self._pins: dict[str, str] = {}

    def pin(self, host: str, ips: list[str]) -> None:
        if ips:
            self._pins[host.lower().rstrip(".").strip("[]")] = ips[0]

    async def connect_tcp(self, host: str, port: int, timeout: float | None = None, local_address: str | None = None, socket_options: list[SOCKET_OPTION] | None = None) -> AsyncNetworkStream:
        pinned_ip = self._pins.get(host.lower().rstrip(".").strip("[]"))
        if not pinned_ip:
            raise ValueError(f"SSRF 防护拦截：缺少已验证 IP pin: {host}")
        return await super().connect_tcp(pinned_ip, port, timeout=timeout, local_address=local_address, socket_options=socket_options)


class _PinnedResponseStream(httpx.AsyncByteStream):
    def __init__(self, stream: Any) -> None:
        self._stream = stream

    async def __aiter__(self):
        async for chunk in self._stream:
            yield chunk

    async def aclose(self) -> None:
        if hasattr(self._stream, "aclose"):
            await self._stream.aclose()


class _PinnedHTTPTransport(httpx.AsyncBaseTransport):
    """Small httpx transport backed by one short-lived httpcore pool with validated DNS pins."""

    def __init__(self) -> None:
        self.backend = _PinnedAnyIOBackend()
        self.pool = httpcore.AsyncConnectionPool(network_backend=self.backend, max_connections=8, max_keepalive_connections=0)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        core_request = httpcore.Request(
            method=request.method,
            url=httpcore.URL(
                scheme=request.url.raw_scheme,
                host=request.url.raw_host,
                port=request.url.port,
                target=request.url.raw_path,
            ),
            headers=request.headers.raw,
            content=request.stream,
            extensions=request.extensions,
        )
        core_response = await self.pool.handle_async_request(core_request)
        return httpx.Response(
            status_code=core_response.status,
            headers=core_response.headers,
            stream=_PinnedResponseStream(core_response.stream),
            extensions=core_response.extensions,
            request=request,
        )

    async def aclose(self) -> None:
        await self.pool.aclose()


def enforce_media_input_policy(media_url: str) -> None:
    """Deterministic pre-flight media URL gate (no DNS, zero network dependency).

    Local dev / historical tests (auth disabled or explicit opt-in) bypass entirely.
    Production (fail-closed): blocks local file paths, metadata hosts and disallowed
    IP literals before any cache lookup or offline fallback runs. Full DNS validation
    still happens at fetch time inside safe_fetch_bytes.
    """
    if is_local_media_allowed():
        return
    if not media_url.startswith(("http://", "https://")):
        raise ValueError("Production mode blocks local file path access")
    host = (urllib.parse.urlparse(media_url).hostname or "").strip().lower()
    if not host or host in BLOCKED_HOSTS or host.endswith(".internal") or host.endswith(".local"):
        raise ValueError(f"安全门禁拦截受限主机: {host or 'empty'}")
    try:
        if _is_disallowed_ip(host):
            raise ValueError(f"安全门禁拦截内网/保留 IP: {host}")
    except ValueError as exc:
        if "安全门禁" in str(exc):
            raise


def verify_skill_discovery_access(request: Request) -> bool:
    """Allow signed-in users or a constant-time SKILL_DISCOVERY_TOKEN presented only in headers."""
    if get_current_user(request) is not None:
        return True
    expected = os.getenv("SKILL_DISCOVERY_TOKEN", "").strip()
    if not expected:
        return False
    supplied = request.headers.get("x-skill-token", "").strip()
    auth = request.headers.get("authorization", "").strip()
    if not supplied and auth.lower().startswith("bearer "):
        supplied = auth[7:].strip()
    return bool(supplied) and hmac.compare_digest(supplied, expected)


async def safe_fetch_bytes(
    url: str,
    *,
    timeout_sec: float = 15.0,
    max_bytes: int = 15 * 1024 * 1024,
    max_redirects: int = 3,
    headers: dict[str, str] | None = None,
    method: str = "GET",
    json_payload: dict[str, Any] | None = None,
) -> tuple[bytes, str]:
    """Downloads remote content safely with per-hop SSRF validation and strict byte cap."""
    current_url = str(url or "")
    if len(current_url.encode("utf-8")) > 16 * 1024:
        raise ValueError("initial url exceeds the 16KB zero-trust input cap")
    req_headers = headers or {"User-Agent": "Momcozy-ADGrowth-Bot/4.0"}
    sensitive_header_names = {"authorization", "proxy-authorization", "x-api-key", "cookie"}
    original_host = (urllib.parse.urlparse(current_url).hostname or "").lower()
    if urllib.parse.urlparse(current_url).scheme == "http" and any(k.lower() in sensitive_header_names for k in req_headers):
        raise ValueError("安全门禁拦截：不得通过明文 HTTP 发送凭证请求头")
    method = method.upper()
    if method not in {"GET", "POST"}:
        raise ValueError(f"safe_fetch_bytes 仅允许 GET/POST，拒绝方法: {method}")

    transport = _PinnedHTTPTransport()
    async with httpx.AsyncClient(timeout=timeout_sec, follow_redirects=False, transport=transport, trust_env=False) as client:
        current_method = method
        current_payload = json_payload if method == "POST" else None
        hop_headers = dict(req_headers)
        for _ in range(max_redirects + 1):
            host, ips = await asyncio.to_thread(validated_public_ip_pins, current_url)
            transport.backend.pin(host, ips)
            async with client.stream(current_method, current_url, headers=hop_headers, json=current_payload) as resp:
                cookies = getattr(client, "cookies", None)
                if cookies is not None:
                    cookies.clear()
                if resp.status_code in (301, 302, 303, 307, 308):
                    loc = resp.headers.get("location", "").strip()
                    if not loc:
                        raise ValueError("重定向缺少 Location 头")
                    next_url = urllib.parse.urljoin(current_url, loc)
                    if len(next_url.encode("utf-8")) > 16 * 1024:
                        raise ValueError("redirect location exceeds the 16KB zero-trust input cap")
                    next_host = (urllib.parse.urlparse(next_url).hostname or "").lower()
                    if next_host != original_host:
                        hop_headers = {k: v for k, v in req_headers.items() if k.lower() not in sensitive_header_names}
                    if urllib.parse.urlparse(next_url).scheme == "http" and any(k.lower() in sensitive_header_names for k in hop_headers):
                        raise ValueError("安全门禁拦截：不得通过明文 HTTP 转发凭证请求头")
                    current_url = next_url
                    if resp.status_code in (301, 302, 303):
                        current_method = "GET"
                        current_payload = None
                    continue
                resp.raise_for_status()
                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes(chunk_size=65536):
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError(f"远程资源超过安全体积上限 (已读 {total} 字节，上限 {max_bytes} 字节)")
                    chunks.append(chunk)
                return b"".join(chunks), str(resp.headers.get("content-type", ""))
        raise ValueError(f"重定向次数超过安全上限 ({max_redirects})")
