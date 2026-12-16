"""Zero-trust redirect uncloaking and deterministic affiliate-network fingerprint extraction."""
from __future__ import annotations

import asyncio
import html
import math
import re
import urllib.parse
from typing import Any

import httpx

from ad_growth.security import _PinnedAnyIOBackend, _PinnedHTTPTransport, validated_public_ip_pins

MAX_UNCLOAK_URL_BYTES = 16 * 1024


def _host(value: str) -> str:
    text = (value or "").strip().lower()
    if not text:
        return ""
    if "://" not in text:
        text = "https://" + text
    return (urllib.parse.urlsplit(text).hostname or "").strip(".")


def registrable_domain(value: str) -> str:
    host = _host(value)
    parts = [p for p in host.split(".") if p]
    if len(parts) <= 2:
        return host
    suffix2 = ".".join(parts[-2:])
    if suffix2 in {"co.uk", "org.uk", "com.au", "com.br", "co.jp"} and len(parts) >= 3:
        return ".".join(parts[-3:])
    return suffix2


AMAZON_RETAIL_DOMAINS = {
    "amazon.com", "amazon.ca", "amazon.co.uk", "amazon.de", "amazon.fr", "amazon.es", "amazon.it",
    "amazon.nl", "amazon.com.au", "amazon.co.jp", "amazon.com.mx", "amazon.com.br", "amazon.in",
    "amazon.sg", "amazon.ae", "amazon.sa",
}


def is_amazon_retail_host(value: str) -> bool:
    host = _host(value)
    return any(host == domain or host.endswith("." + domain) for domain in AMAZON_RETAIL_DOMAINS)


def _domain_matches(host_or_url: str, domain: str) -> bool:
    host = _host(host_or_url)
    return host == domain or host.endswith("." + domain)


def _query(url: str) -> dict[str, list[str]]:
    merged: dict[str, list[str]] = {}
    for key, values in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query, keep_blank_values=True).items():
        merged.setdefault(str(key).lower(), []).extend(values)
    return merged


def _first(query: dict[str, list[str]], *names: str) -> tuple[str, str]:
    lowered = {str(k).lower(): v for k, v in query.items()}
    for name in names:
        values = lowered.get(name.lower()) or []
        if values and str(values[0]).strip():
            return name, str(values[0]).strip()
    return "", ""


def _path_code(path: str, prefix: str) -> str:
    match = re.search(re.escape(prefix) + r"/([^/?#]+)", path, re.I)
    return urllib.parse.unquote(match.group(1)) if match else ""


def _fingerprint(network: str, publisher_id: str = "", matched_param: str = "", hop_index: int = 0, sub_id: str = "", associate_tag: str = "", promo_code: str = "") -> dict[str, Any]:
    return {
        "is_affiliate": True, "network": network, "publisher_id": publisher_id, "sub_id": sub_id,
        "associate_tag": associate_tag, "promo_code": promo_code,
        "matched_hop_index": hop_index, "matched_param": matched_param,
    }


def _negative_fingerprint() -> dict[str, Any]:
    return {"is_affiliate": False, "network": "", "publisher_id": "", "sub_id": "", "associate_tag": "", "promo_code": "", "matched_hop_index": -1, "matched_param": ""}


def extract_affiliate_fingerprint(url: str, hop_index: int = 0) -> dict[str, Any]:
    """Extract deterministic affiliate-network identity from one URL without inventing missing IDs."""
    if not url:
        return _negative_fingerprint()
    split = urllib.parse.urlsplit(url)
    host = (split.hostname or "").lower()
    path = split.path or ""
    query = _query(url)

    impact_hosts = ("pxf.io", "ojrq.net", "evyy.net", "sjv.io")
    if any(_domain_matches(host, d) for d in impact_hosts) or "irclickid" in query or "irgwc" in query:
        publisher = _path_code(path, "/c")
        param = "irclickid" if "irclickid" in query else "irgwc" if "irgwc" in query else "impact_tracking_domain"
        return _fingerprint("Impact", publisher, param, hop_index, sub_id=_first(query, "subid", "sub_id")[1])
    if _domain_matches(host, "shareasale.com") and path.startswith("/r.cfm"):
        param, publisher = _first(query, "u")
        return _fingerprint("ShareASale", publisher, param or "shareasale_r_cfm", hop_index)
    if _domain_matches(host, "awin1.com") and "cread.php" in path:
        param, publisher = _first(query, "awinaffid")
        return _fingerprint("Awin", publisher, param or "awin_cread", hop_index)
    if any(_domain_matches(host, d) for d in ("anrdoezrs.net", "dpbolvw.net", "tkqlhce.com", "jdoqocy.com")) or "cjevent" in query:
        match = re.search(r"(?:click|lk)-(\d+)-", path)
        return _fingerprint("CJ Affiliate", match.group(1) if match else "", "cjevent" if "cjevent" in query else "cj_tracking_domain", hop_index)
    if _domain_matches(host, "click.linksynergy.com"):
        param, publisher = _first(query, "id")
        return _fingerprint("Rakuten", publisher, param or "linksynergy", hop_index)
    for network, domain in (("PartnerBoost", "partnerboost.com"), ("Linkbux", "linkbux.com"), ("BrandReward", "brandreward.com")):
        if _domain_matches(host, domain):
            param, publisher = _first(query, "uid", "aff_id", "pb_aff_id")
            return _fingerprint(network, publisher, param or "tracking_domain", hop_index)
    if "rfsn" in query:
        return _fingerprint("Refersion", str(query["rfsn"][0]), "rfsn", hop_index)
    if "ef_tid" in query or "aff_id" in query and "everflow" in host:
        param, publisher = _first(query, "ef_tid", "aff_id")
        return _fingerprint("Everflow", publisher, param, hop_index)
    if _domain_matches(host, "levanta.io"):
        return _fingerprint("Levanta", _path_code(path, "/click"), "levanta_tracking_path", hop_index)
    if _domain_matches(host, "archeraffiliates.com"):
        return _fingerprint("Archer Affiliates", _path_code(path, "/track"), "archer_tracking_path", hop_index)
    if "tag" in query and is_amazon_retail_host(host):
        tag = str(query["tag"][0])
        if re.search(r"-2[012]$", tag):
            return _fingerprint("Amazon Associates", "", "tag", hop_index, associate_tag=tag)
    if _domain_matches(host, "go.redirectingat.com"):
        param, publisher = _first(query, "id")
        return _fingerprint("Skimlinks", publisher, param or "skimlinks_domain", hop_index)
    if _domain_matches(host, "redirect.viglink.com"):
        return _fingerprint("Sovrn", "", "viglink_domain", hop_index)
    utm_medium = str((query.get("utm_medium") or [""])[0]).lower()
    utm_source = str((query.get("utm_source") or [""])[0]).lower()
    if utm_medium == "affiliate" or utm_source.startswith("aff_"):
        _param, publisher = _first(query, "utm_campaign", "utm_content")
        return _fingerprint("Generic UTM Affiliate", publisher, "utm_medium" if utm_medium == "affiliate" else "utm_source", hop_index)
    return _negative_fingerprint()


def _decode_candidate(value: str) -> str:
    text = value
    for _ in range(6):
        decoded = urllib.parse.unquote(text)
        if decoded == text:
            break
        text = decoded
    return text.strip()


def static_unwrap_url(url: str, max_depth: int = 6) -> list[str]:
    """Unwrap deterministic nested redirect parameters without opening any socket."""
    keys = ("url", "u", "ued", "p", "dest", "redirect", "dl", "urllink")
    seen = {url}
    unwrapped: list[str] = []
    frontier = [url]
    for _ in range(max_depth):
        next_frontier: list[str] = []
        for current in frontier:
            query = _query(current)
            for key in keys:
                for value in query.get(key) or []:
                    decoded = _decode_candidate(value)
                    if decoded.startswith(("http://", "https://")) and len(decoded.encode("utf-8")) <= MAX_UNCLOAK_URL_BYTES and decoded not in seen and len(seen) < 64:
                        seen.add(decoded)
                        unwrapped.append(decoded)
                        next_frontier.append(decoded)
        if not next_frontier:
            break
        frontier = next_frontier
    return unwrapped


def scan_affiliate_fingerprint_chain(urls: list[str]) -> dict[str, Any]:
    for index, url in enumerate(urls):
        fp = extract_affiliate_fingerprint(url, hop_index=index)
        if fp["is_affiliate"]:
            return fp
    return _negative_fingerprint()


def _scan_fingerprint_chain(urls: list[str]) -> dict[str, Any]:
    return scan_affiliate_fingerprint_chain(urls)


def _meta_refresh_url(body: str) -> str:
    match = re.search(r'<meta[^>]+http-equiv=["\']refresh["\'][^>]+content=["\'][^;]+;\s*url=([^"\']+)', body, re.I)
    if not match:
        match = re.search(r'<meta[^>]+content=["\'][^;]+;\s*url=([^"\']+)["\'][^>]+http-equiv=["\']refresh["\']', body, re.I)
    return html.unescape(match.group(1).strip()) if match else ""




_validated_public_ip_pins = validated_public_ip_pins


async def _network_uncloak(start_url: str, max_hops: int) -> tuple[list[dict[str, Any]], str, str]:
    hops: list[dict[str, Any]] = []
    current = start_url
    blocked = ""
    headers = {"User-Agent": "Momcozy-BrandGuard/4.8", "Accept-Encoding": "identity"}
    transport = _PinnedHTTPTransport()
    async with httpx.AsyncClient(follow_redirects=False, timeout=5.0, transport=transport, trust_env=False) as client:
        for index in range(max_hops):
            hop: dict[str, Any] = {"url": current, "status": 0, "location": "", "content_type": "", "guard_result": "", "block_reason": ""}
            try:
                host, ips = await asyncio.to_thread(_validated_public_ip_pins, current)
                transport.backend.pin(host, ips)
                hop["guard_result"] = "PASS_PUBLIC_URL"
            except ValueError as exc:
                hop["guard_result"] = "BLOCKED_SSRF_GUARD"
                hop["block_reason"] = str(exc)
                hops.append(hop)
                blocked = str(exc)
                break
            try:
                async with client.stream("GET", current, headers=headers) as resp:
                    content_type = str(resp.headers.get("content-type", ""))
                    location = str(resp.headers.get("location", ""))
                    hop.update({"status": resp.status_code, "location": location, "content_type": content_type})
                    hops.append(hop)
                    cookies = getattr(client, "cookies", None)
                    if cookies is not None:
                        cookies.clear()
                    if resp.status_code in (301, 302, 303, 307, 308):
                        if not location:
                            blocked = "REDIRECT_MISSING_LOCATION"
                            break
                        redirect_target = urllib.parse.urljoin(current, location)
                        if len(redirect_target.encode("utf-8")) > MAX_UNCLOAK_URL_BYTES:
                            hop["block_reason"] = "URL_EXCEEDS_16KB_CAP"
                            blocked = "URL_EXCEEDS_16KB_CAP"
                            break
                        current = redirect_target
                        continue
                    if resp.status_code >= 500:
                        blocked = f"UPSTREAM_STATUS_{resp.status_code}"
                        break
                    if resp.status_code == 200 and "html" in content_type.lower():
                        encoding = str(resp.headers.get("content-encoding", "")).lower()
                        if encoding and encoding != "identity":
                            hop["block_reason"] = "UNSUPPORTED_CONTENT_ENCODING"
                            blocked = "UNSUPPORTED_CONTENT_ENCODING"
                            break
                        body_bytes = b""
                        async for chunk in resp.aiter_bytes(chunk_size=4096):
                            body_bytes += chunk
                            if len(body_bytes) >= 16 * 1024:
                                body_bytes = body_bytes[:16 * 1024]
                                break
                        meta = _meta_refresh_url(body_bytes.decode("utf-8", errors="ignore"))
                        if meta:
                            meta_target = urllib.parse.urljoin(current, meta)
                            if len(meta_target.encode("utf-8")) > MAX_UNCLOAK_URL_BYTES:
                                hop["block_reason"] = "URL_EXCEEDS_16KB_CAP"
                                blocked = "URL_EXCEEDS_16KB_CAP"
                                break
                            current = meta_target
                            continue
                    break
            except (httpx.TimeoutException, httpx.NetworkError, httpx.ProtocolError, httpx.InvalidURL, ValueError) as exc:
                hop["block_reason"] = type(exc).__name__
                if hop not in hops:
                    hops.append(hop)
                blocked = type(exc).__name__
                break
        else:
            blocked = "MAX_HOPS_EXCEEDED"
    return hops, current, blocked


def _validated_max_hops(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("max_hops must be an integer between 1 and 8")
    if isinstance(value, int):
        number = value
    elif isinstance(value, float) and math.isfinite(value) and value.is_integer():
        number = int(value)
    else:
        raise ValueError("max_hops must be an integer between 1 and 8")
    if not 1 <= number <= 8:
        raise ValueError("max_hops must be an integer between 1 and 8")
    return number


async def uncloak_redirect_chain(url: str, *, max_hops: int = 8, allow_network: bool = False) -> dict[str, Any]:
    max_hops = _validated_max_hops(max_hops)
    if not str(url or "").startswith(("http://", "https://")):
        raise ValueError("url must be an http/https URL")
    if len(str(url).encode("utf-8")) > MAX_UNCLOAK_URL_BYTES:
        raise ValueError("url exceeds the 16KB zero-trust input cap")
    static_urls = static_unwrap_url(url)
    chain = [url] + static_urls
    start = chain[-1]
    hops: list[dict[str, Any]] = []
    blocked = ""
    final_url = start
    if allow_network:
        hops, final_url, blocked = await _network_uncloak(start, max_hops)
        network_urls: list[str] = []
        for hop_item in hops:
            hop_url = str(hop_item.get("url") or "")
            candidates = [hop_url] + static_unwrap_url(hop_url)
            if hop_item.get("location"):
                redirect_target = urllib.parse.urljoin(hop_url, str(hop_item.get("location") or ""))
                candidates.extend([redirect_target] + static_unwrap_url(redirect_target))
            for candidate in candidates:
                if candidate and len(candidate.encode("utf-8")) <= MAX_UNCLOAK_URL_BYTES and candidate not in network_urls:
                    network_urls.append(candidate)
        chain.extend(u for u in network_urls if u not in chain)
        if final_url not in chain:
            chain.append(final_url)
    fp = _scan_fingerprint_chain(chain)
    terminal_observed = bool(allow_network and not blocked)
    basis = "network_observed_terminal" if terminal_observed else "network_partial_blocked" if allow_network else "static_innermost_unverified"
    return {
        "input_url": url, "final_url": final_url, "final_domain": registrable_domain(final_url),
        "final_url_basis": basis,
        "terminal_observed": terminal_observed,
        "hop_count": len(hops), "hops": hops, "static_unwrapped_urls": static_urls,
        "network_used": bool(allow_network), "blocked_reason": blocked,
        "fingerprint": fp, "verdict": "P0_AFFILIATE_TM_HIJACK" if fp["is_affiliate"] else "",
    }
