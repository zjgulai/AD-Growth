"""Step 22 / v4.8 redirect-uncloak SSRF and DNS-pinning regression tests."""
import asyncio
import pytest

def test_network_uncloak_pins_the_exact_validated_dns_ip_for_tcp_connect(monkeypatch):
    import socket
    import anyio
    import ad_growth.redirect_uncloaker as uncloaker

    original_getaddrinfo = socket.getaddrinfo
    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host == "pinned.example":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        return original_getaddrinfo(host, port, *args, **kwargs)

    connect_hosts = []
    class FakeStream:
        pass
    async def fake_connect_tcp(remote_host, remote_port, local_host=None):
        connect_hosts.append((remote_host, remote_port))
        return FakeStream()

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(anyio, "connect_tcp", fake_connect_tcp)
    host, ips = uncloaker._validated_public_ip_pins("https://pinned.example/start")
    backend = uncloaker._PinnedAnyIOBackend()
    backend.pin(host, ips)
    asyncio.run(backend.connect_tcp("pinned.example", 443, timeout=1.0))
    assert connect_hosts == [("93.184.216.34", 443)]


def test_network_uncloak_uses_one_atomic_public_resolution_for_validation_and_pinning(monkeypatch):
    import socket
    import ad_growth.redirect_uncloaker as uncloaker

    calls = {"count": 0}
    original_getaddrinfo = socket.getaddrinfo
    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host == "rebinding.example":
            calls["count"] += 1
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        return original_getaddrinfo(host, port, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    host, ips = uncloaker._validated_public_ip_pins("https://rebinding.example/start")
    assert host == "rebinding.example"
    assert ips == ["93.184.216.34"]
    assert calls["count"] == 1


def test_network_uncloak_invalid_redirect_url_is_recorded_not_raised(monkeypatch):
    import socket
    import httpx
    import ad_growth.brand_bidding_guard as guard
    import ad_growth.redirect_uncloaker as uncloaker

    original_getaddrinfo = socket.getaddrinfo
    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host == "safe-invalid.example":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        return original_getaddrinfo(host, port, *args, **kwargs)
    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        def stream(self, method, url, headers=None):
            raise httpx.InvalidURL("invalid redirect target")

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(uncloaker.httpx, "AsyncClient", FakeClient)
    result = asyncio.run(guard.uncloak_redirect_chain("https://safe-invalid.example/start", allow_network=True))
    assert result["blocked_reason"] == "InvalidURL"
    assert result["hops"][-1]["block_reason"] == "InvalidURL"


def test_network_discovered_redirect_location_is_statically_unwrapped_for_fingerprint(monkeypatch):
    import socket
    import urllib.parse
    import ad_growth.brand_bidding_guard as guard
    import ad_growth.redirect_uncloaker as uncloaker

    original_getaddrinfo = socket.getaddrinfo
    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host in {"safe-hop.example", "tracker.example", "momcozy.com"}:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        return original_getaddrinfo(host, port, *args, **kwargs)
    nested = "https://tracker.example/click?u=" + urllib.parse.quote("https://pxf.io/c/482910/123/456?irclickid=abc", safe="")
    class FakeResponse:
        def __init__(self, url):
            self.status_code = 302 if url == "https://safe-hop.example/start" else 200
            self.headers = {"location": nested} if self.status_code == 302 else {"content-type": "text/html"}
        async def aiter_bytes(self, chunk_size=4096):
            yield b"done"
    class FakeStream:
        def __init__(self, url):
            self.url = url
        async def __aenter__(self):
            return FakeResponse(self.url)
        async def __aexit__(self, *args):
            return False
    requested = []
    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        def stream(self, method, url, headers=None):
            requested.append(url)
            return FakeStream(url)

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(uncloaker.httpx, "AsyncClient", FakeClient)
    result = asyncio.run(guard.uncloak_redirect_chain("https://safe-hop.example/start", allow_network=True))
    assert requested[:2] == ["https://safe-hop.example/start", nested]
    assert result["fingerprint"]["network"] == "Impact"
    assert result["fingerprint"]["publisher_id"] == "482910"
    assert result["verdict"] == "P0_AFFILIATE_TM_HIJACK"


def test_network_uncloak_refuses_compressed_response_instead_of_decompression_bomb(monkeypatch):
    import socket
    import ad_growth.brand_bidding_guard as guard
    import ad_growth.redirect_uncloaker as uncloaker

    original_getaddrinfo = socket.getaddrinfo
    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host == "compressed.example":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        return original_getaddrinfo(host, port, *args, **kwargs)
    class FakeResponse:
        status_code = 200
        headers = {"content-type": "text/html", "content-encoding": "gzip"}
        async def aiter_bytes(self, chunk_size=4096):
            yield b"x" * 16384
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
        def stream(self, method, url, headers=None):
            assert headers.get("Accept-Encoding") == "identity"
            return FakeStream()

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(uncloaker.httpx, "AsyncClient", FakeClient)
    result = asyncio.run(guard.uncloak_redirect_chain("https://compressed.example/start", allow_network=True))
    assert result["blocked_reason"] == "UNSUPPORTED_CONTENT_ENCODING"
    assert result["hops"][-1]["block_reason"] == "UNSUPPORTED_CONTENT_ENCODING"


def test_ssrf_validation_canonicalizes_trailing_dot_hostnames_before_suffix_blocking(monkeypatch):
    import socket
    from ad_growth.security import validate_public_http_url

    def fail_dns(host, *args, **kwargs):
        raise AssertionError(f"DNS must not be consulted for blocked trailing-dot host {host}")

    monkeypatch.setattr(socket, "getaddrinfo", fail_dns)
    with pytest.raises(ValueError, match="受限主机"):
        validate_public_http_url("https://service.internal./admin")
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [])
    with pytest.raises(ValueError, match="域名解析失败"):
        validate_public_http_url("https://empty-dns-answer.example/")


def test_uncloak_ip_pinning_canonicalizes_trailing_dot_hostname(monkeypatch):
    import socket
    import ad_growth.redirect_uncloaker as uncloaker

    seen = []
    def fake_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        seen.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    host, ips = uncloaker._validated_public_ip_pins("https://Example.COM./x")
    assert host == "example.com"
    assert ips == ["93.184.216.34"]
    assert seen and seen[0] in {"example.com", "example.com."}


def test_uncloak_ipv6_literal_pinning_and_disallowed_ipv6_regression(monkeypatch):
    import socket
    import anyio
    import ad_growth.redirect_uncloaker as uncloaker
    from ad_growth.security import validate_public_http_url

    def fake_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
        return [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2001:4860:4860::8888", port, 0, 0))]

    connect_hosts = []
    class FakeStream:
        pass
    async def fake_connect_tcp(remote_host, remote_port, local_host=None):
        connect_hosts.append((remote_host, remote_port))
        return FakeStream()

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(anyio, "connect_tcp", fake_connect_tcp)
    assert validate_public_http_url("https://[2001:4860:4860::8888]/x")
    host, ips = uncloaker._validated_public_ip_pins("https://[2001:4860:4860::8888]/x")
    backend = uncloaker._PinnedAnyIOBackend()
    backend.pin(host, ips)
    asyncio.run(backend.connect_tcp("[2001:4860:4860::8888]", 443, timeout=1.0))
    assert connect_hosts == [("2001:4860:4860::8888", 443)]
    with pytest.raises(ValueError):
        validate_public_http_url("https://[::1]/x")
    with pytest.raises(ValueError):
        validate_public_http_url("https://[fe80::1%25eth0]/x")


def test_network_uncloak_clears_redirect_cookies_between_hops(monkeypatch):
    import socket
    import ad_growth.brand_bidding_guard as guard
    import ad_growth.redirect_uncloaker as uncloaker

    original_getaddrinfo = socket.getaddrinfo
    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host in {"cookie-hop.example", "final.example"}:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        return original_getaddrinfo(host, port, *args, **kwargs)
    class FakeResponse:
        def __init__(self, url):
            self.status_code = 302 if "cookie-hop" in url else 200
            self.headers = {"location": "https://final.example/land", "set-cookie": "tracking=1"} if self.status_code == 302 else {"content-type": "text/html"}
        async def aiter_bytes(self, chunk_size=4096):
            yield b"done"
    class FakeStream:
        def __init__(self, url):
            self.url = url
        async def __aenter__(self):
            return FakeResponse(self.url)
        async def __aexit__(self, *args):
            return False
    class FakeCookies:
        def __init__(self):
            self.clear_calls = 0
        def clear(self):
            self.clear_calls += 1
    created_clients = []
    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.cookies = FakeCookies()
            created_clients.append(self)
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        def stream(self, method, url, headers=None):
            return FakeStream(url)

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(uncloaker.httpx, "AsyncClient", FakeClient)
    result = asyncio.run(guard.uncloak_redirect_chain("https://cookie-hop.example/start", allow_network=True))
    assert result["final_url"] == "https://final.example/land"
    assert result["hop_count"] == 2
    assert result["blocked_reason"] == ""
    assert created_clients[0].cookies.clear_calls >= 1


def test_uncloak_rejects_oversized_url_before_regex_or_network_work():
    import ad_growth.brand_bidding_guard as guard
    with pytest.raises(ValueError, match="16KB"):
        asyncio.run(guard.uncloak_redirect_chain("https://example.com/" + "x" * 16384, allow_network=False))


def test_network_uncloak_blocks_oversized_redirect_location_before_next_request(monkeypatch):
    import socket
    import ad_growth.brand_bidding_guard as guard
    import ad_growth.redirect_uncloaker as uncloaker

    original_getaddrinfo = socket.getaddrinfo
    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host == "oversized-redirect.example":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]
        return original_getaddrinfo(host, port, *args, **kwargs)
    long_location = "https://oversized-redirect.example/" + "x" * 17000
    class FakeResponse:
        status_code = 302
        headers = {"location": long_location}
        async def aiter_bytes(self, chunk_size=4096):
            yield b""
    class FakeStream:
        async def __aenter__(self):
            return FakeResponse()
        async def __aexit__(self, *args):
            return False
    requested = []
    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        def stream(self, method, url, headers=None):
            requested.append(url)
            return FakeStream()

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    monkeypatch.setattr(uncloaker.httpx, "AsyncClient", FakeClient)
    result = asyncio.run(guard.uncloak_redirect_chain("https://oversized-redirect.example/start", allow_network=True))
    assert requested == ["https://oversized-redirect.example/start"]
    assert result["blocked_reason"] == "URL_EXCEEDS_16KB_CAP"
    assert len(result["final_url"].encode("utf-8")) <= 16 * 1024


def test_uncloak_max_hops_rejects_bool_non_integer_and_nan_cleanly():
    import math
    import ad_growth.brand_bidding_guard as guard

    for bad in (True, False, 1.5, math.nan, "4", None):
        with pytest.raises(ValueError, match="max_hops"):
            asyncio.run(guard.uncloak_redirect_chain("https://example.com/x", max_hops=bad, allow_network=False))


def test_ssrf_guard_blocks_cgnat_and_ipv4_mapped_metadata_literals():
    from ad_growth.security import is_disallowed_ip, validate_public_http_url

    blocked_hosts = [
        "100.64.0.1",
        "100.100.100.200",
        "100.127.255.254",
        "::ffff:100.64.0.1",
        "::ffff:100.100.100.200",
    ]
    for host in blocked_hosts:
        assert is_disallowed_ip(host), host
        bracketed = f"[{host}]" if ":" in host else host
        with pytest.raises(ValueError):
            validate_public_http_url(f"http://{bracketed}/metadata")

    assert not is_disallowed_ip("100.128.0.1")
