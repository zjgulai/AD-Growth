"""Zero-trust credential vault: stdlib Encrypt-then-MAC storage and zero-echo provider readiness."""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
import urllib.parse
from pathlib import Path
from typing import Any, Awaitable, Callable

import duckdb
import httpx

from ad_growth.config import settings
from ad_growth.db_lock import DB_WRITE_LOCK
from ad_growth.security import _session_secret, safe_fetch_bytes, validate_public_http_url

TABLE_NAME = "provider_credentials"
FetchFn = Callable[..., Awaitable[tuple[bytes, str]]]


def _spec(name: str, tier: str, priority: int, free_benefit: str, apply_url: str, pinned_hosts: tuple[str, ...], verify_url: str, auth_scheme: str) -> dict[str, Any]:
    return {"name": name, "tier": tier, "priority": priority, "free_benefit": free_benefit, "apply_url": apply_url, "pinned_hosts": pinned_hosts, "verify_url": verify_url, "auth_scheme": auth_scheme}


PROVIDER_KEY_SPECS: dict[str, dict[str, Any]] = {
    "MONID_API_KEY": _spec("Monid.ai (Agent 工具聚合网关)", "Tier 0 必配免费层", 0, "注册送 $1 + Simple Free Tools 每日 200 次 $0 抓 YouTube 字幕/评论、Reddit、TikTok", "https://monid.ai", ("api.monid.ai", "mcp.monid.ai"), "https://api.monid.ai/v1/runs?limit=1", "bearer"),
    "SCRAPECREATORS_API_KEY": _spec("ScrapeCreators (Meta/社媒广告库直连)", "Tier 1 按次主力", 1, "约 $0.00188/次，驱动 Entry-C Meta 两级漏斗；注册通常含测试 credits", "https://scrapecreators.com", ("api.scrapecreators.com",), "https://api.scrapecreators.com/v1/account/credit-balance", "x-api-key"),
    "TIKHUB_API_KEY": _spec("TikHub (TikTok 广告/达人按量直连)", "Tier 1 按次主力", 2, "约 $0.0015/次，驱动 Entry-C TikTok 雷达、YouTube 简介扒链与达人公开指标核验", "https://tikhub.io", ("api.tikhub.io",), "https://api.tikhub.io/api/v1/tikhub/user/get_user_info", "bearer"),
    "EXA_API_KEY": _spec("Exa.ai (语义搜索与外链雷达)", "Tier 2 按需选配", 8, "语义搜索与 highlights/外链抓取，按响应 costDollars 计费", "https://exa.ai", ("api.exa.ai", "mcp.exa.ai"), "https://api.exa.ai/search", "x-api-key"),
    "APIFY_API_TOKEN": _spec("Apify Actors (Entry-B 深度抓取)", "Tier 2 候选兜底", 3, "Entry-B 深度抓取兜底；按实际 Actor 用量计费", "https://console.apify.com", ("api.apify.com",), "https://api.apify.com/v2/users/me", "bearer"),
    "FIRECRAWL_API_KEY": _spec("Firecrawl (动态反爬落地页转 Markdown)", "Tier 2 按需选配", 4, "动态反爬落地页转 Markdown；按 credits 用量计费", "https://www.firecrawl.dev", ("api.firecrawl.dev",), "https://api.firecrawl.dev/v2/team/credit-usage", "bearer"),
    "DATAFORSEO_API_KEY": _spec("DataForSEO (Amazon 评论/SERP 按次接口)", "Tier 2 按需选配", 5, "Amazon 评论/SERP 按次接口；密钥格式必须为 login:password", "https://dataforseo.com", ("api.dataforseo.com",), "https://api.dataforseo.com/v3/appendix/user_data", "basic-colon"),
    "LITESCRAPE_API_KEY": _spec("Litescrape (超低价 Google SERP)", "Tier 2 按需选配", 6, "超低价 Google SERP，约 $0.00015/次；新 Key 通常含少量免费调用", "https://litescrape.com", ("api.litescrape.com",), "https://api.litescrape.com/api/keys/status", "bearer"),
    "PROXY_API_KEY": _spec("LLM 多模态中转站 API Key (Gemini Flash 抽帧/分类)", "核心推理源", 7, "多模态抽帧/分类核心推理源；验活仅向 settings.proxy_base_url 的 /models 只读检查", "", (), "", "proxy-models"),
}


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _db_path(store_or_db_path: Any) -> str:
    root_path = getattr(store_or_db_path, "root_db_path", None)
    if root_path:
        return str(root_path)
    if hasattr(store_or_db_path, "db_path"):
        return str(store_or_db_path.db_path)
    if store_or_db_path:
        return str(store_or_db_path)
    return os.getenv("DUCKDB_PATH", settings.duckdb_path)


def _connect(store_or_db_path: Any) -> duckdb.DuckDBPyConnection:
    root_path = getattr(store_or_db_path, "root_db_path", None)
    if root_path:
        path = Path(str(root_path))
        path.parent.mkdir(parents=True, exist_ok=True)
        return duckdb.connect(str(path))
    if hasattr(store_or_db_path, "_conn"):
        return store_or_db_path._conn()
    path = Path(_db_path(store_or_db_path))
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path))


def ensure_credential_vault_table(store_or_db_path: Any) -> None:
    with DB_WRITE_LOCK, _connect(store_or_db_path) as con:
        con.execute(f"""
            CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
                key_name VARCHAR PRIMARY KEY, secret_ciphertext VARCHAR, masked_preview VARCHAR,
                updated_at VARCHAR, updated_by VARCHAR, last_verify_status VARCHAR,
                last_verified_at VARCHAR, verify_detail VARCHAR
            )
        """)


def _credential_row(store_or_db_path: Any, key_name: str) -> tuple | None:
    try:
        with _connect(store_or_db_path) as con:
            return con.execute(f"SELECT key_name,secret_ciphertext,masked_preview,updated_at,updated_by,last_verify_status,last_verified_at,verify_detail FROM {TABLE_NAME} WHERE key_name=?", [key_name]).fetchone()
    except (duckdb.CatalogException, duckdb.IOException):
        return None


def _keys() -> tuple[bytes, bytes]:
    master = _session_secret()
    return (
        hmac.new(master, b"ad-growth-vault-enc-v1", hashlib.sha256).digest(),
        hmac.new(master, b"ad-growth-vault-mac-v1", hashlib.sha256).digest(),
    )


def _xor_hmac_stream(data: bytes, enc_key: bytes, nonce: bytes) -> bytes:
    out = bytearray()
    for idx in range((len(data) + 31) // 32):
        stream = hmac.new(enc_key, nonce + idx.to_bytes(4, "big"), hashlib.sha256).digest()
        out.extend(a ^ b for a, b in zip(data[idx * 32:(idx + 1) * 32], stream))
    return bytes(out)


def encrypt_secret(plaintext: str) -> str:
    raw = (plaintext or "").encode("utf-8")
    if not raw:
        raise ValueError("secret must not be empty")
    enc_key, mac_key = _keys()
    nonce = secrets.token_bytes(16)
    ciphertext = _xor_hmac_stream(raw, enc_key, nonce)
    tag = hmac.new(mac_key, b"v1" + nonce + ciphertext, hashlib.sha256).hexdigest()
    b64 = lambda x: base64.b64encode(x).decode("ascii")
    return f"enc:v1:{b64(nonce)}:{b64(ciphertext)}:{tag}"


def decrypt_secret(payload: str) -> str:
    parts = str(payload or "").split(":")
    if len(parts) != 5 or parts[:2] != ["enc", "v1"]:
        raise ValueError("Vault payload format invalid")
    try:
        nonce = base64.b64decode(parts[2].encode("ascii"), validate=True)
        ciphertext = base64.b64decode(parts[3].encode("ascii"), validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("Vault payload format invalid") from exc
    enc_key, mac_key = _keys()
    expected = hmac.new(mac_key, b"v1" + nonce + ciphertext, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, parts[4]):
        raise ValueError("Vault MAC verification failed")
    return _xor_hmac_stream(ciphertext, enc_key, nonce).decode("utf-8")


def mask_secret(secret: str) -> str:
    clean = (secret or "").strip()
    return "••••" + clean[-4:] if len(clean) >= 10 else "••••••••"


def _env_value(key_name: str) -> str:
    return os.getenv(key_name, "").strip() or str(getattr(settings, key_name.lower(), "") or "").strip()


def resolve_secret(store_or_db_path: Any, key_name: str) -> str:
    """Resolve with runtime priority: web_vault > env/settings > empty."""
    if key_name not in PROVIDER_KEY_SPECS:
        return ""
    row = _credential_row(store_or_db_path, key_name)
    if row and str(row[1] or "").strip():
        return decrypt_secret(str(row[1])).strip()
    return _env_value(key_name)


def resolve_live_llm_key(store_or_db_path: Any = None) -> str:
    key = resolve_secret(store_or_db_path, "PROXY_API_KEY")
    return key if key and not key.startswith("your-") else ""


def save_provider_credential(store_or_db_path: Any, key_name: str, secret: str, *, updated_by: str = "") -> dict[str, Any]:
    if key_name not in PROVIDER_KEY_SPECS:
        raise ValueError(f"unknown provider key: {key_name}")
    clean = str(secret or "").strip()
    if not clean:
        raise ValueError("secret must not be empty")
    if len(clean) > 4096:
        raise ValueError("secret exceeds 4096-byte safety limit")
    ensure_credential_vault_table(store_or_db_path)
    encrypted = encrypt_secret(clean)
    with DB_WRITE_LOCK, _connect(store_or_db_path) as con:
        old = con.execute(f"SELECT last_verify_status,last_verified_at,verify_detail FROM {TABLE_NAME} WHERE key_name=?", [key_name]).fetchone() or ("", "", "")
        con.execute(f"DELETE FROM {TABLE_NAME} WHERE key_name=?", [key_name])
        con.execute(f"INSERT INTO {TABLE_NAME} VALUES (?,?,?,?,?,?,?,?)", [key_name, encrypted, mask_secret(clean), _now(), updated_by, old[0], old[1], old[2]])
    return {"key_name": key_name, "saved": True, "source": "web_vault", "masked_preview": mask_secret(clean)}


def delete_provider_credential(store_or_db_path: Any, key_name: str) -> bool:
    if key_name not in PROVIDER_KEY_SPECS:
        raise ValueError(f"unknown provider key: {key_name}")
    ensure_credential_vault_table(store_or_db_path)
    with DB_WRITE_LOCK, _connect(store_or_db_path) as con:
        con.execute(f"DELETE FROM {TABLE_NAME} WHERE key_name=?", [key_name])
    return True


def _row_map(row: tuple | None) -> dict[str, Any]:
    names = ("key_name", "secret_ciphertext", "masked_preview", "updated_at", "updated_by", "last_verify_status", "last_verified_at", "verify_detail")
    return {name: (row[idx] or "") if row else "" for idx, name in enumerate(names)}


def credential_sources_map(store_or_db_path: Any) -> dict[str, str]:
    try:
        with _connect(store_or_db_path) as con:
            stored = {str(r[0]): bool(r[1]) for r in con.execute(f"SELECT key_name,secret_ciphertext FROM {TABLE_NAME}").fetchall()}
    except (duckdb.CatalogException, duckdb.IOException):
        stored = {}
    return {
        key: "web_vault" if stored.get(key) else ("env" if _env_value(key) else "unconfigured")
        for key in PROVIDER_KEY_SPECS
    }


def credential_source(store_or_db_path: Any, key_name: str) -> str:
    return credential_sources_map(store_or_db_path).get(key_name, "unconfigured")


def list_provider_credentials(store_or_db_path: Any, *, role: str = "admin") -> dict[str, Any]:
    ensure_credential_vault_table(store_or_db_path)
    rows = []
    sources = credential_sources_map(store_or_db_path)
    for key_name, spec in sorted(PROVIDER_KEY_SPECS.items(), key=lambda item: item[1]["priority"]):
        row = _row_map(_credential_row(store_or_db_path, key_name))
        source = sources[key_name]
        configured = source != "unconfigured"
        active_secret = resolve_secret(store_or_db_path, key_name) if configured else ""
        rows.append({
            "key_name": key_name, "name": spec["name"], "tier": spec["tier"], "priority": spec["priority"],
            "free_benefit": spec["free_benefit"], "apply_url": spec["apply_url"], "is_configured": configured,
            "source": source, "masked_preview": mask_secret(active_secret) if role == "admin" and configured else "",
            "updated_at": row["updated_at"], "updated_by": row["updated_by"],
            "last_verify_status": row["last_verify_status"], "last_verified_at": row["last_verified_at"],
        })
    return {"credentials": rows, "configured_count": sum(1 for row in rows if row["is_configured"]), "total_count": len(rows), "zero_echo": True}


def pinned_https_base_url(key_name: str, env_var: str, default: str) -> str:
    """Resolve a provider base URL while keeping credential-bearing traffic on the hard-pinned official host."""
    raw = os.getenv(env_var, default).strip().rstrip("/") or default
    parsed = urllib.parse.urlparse(raw)
    host = (parsed.hostname or "").lower()
    pinned = tuple(PROVIDER_KEY_SPECS[key_name].get("pinned_hosts") or ())
    if parsed.scheme != "https" or host not in pinned:
        raise ValueError(f"{env_var} must remain on the pinned official HTTPS host for {key_name}")
    return raw


def _format_error(key_name: str, secret: str) -> str:
    if len(secret) < 8:
        return "FORMAT_INVALID_TOO_SHORT"
    if any(ch.isspace() for ch in secret):
        return "FORMAT_INVALID_WHITESPACE"
    if key_name == "DATAFORSEO_API_KEY" and ":" not in secret:
        return "FORMAT_INVALID_REQUIRES_LOGIN_PASSWORD_COLON"
    return ""


def _verify_request(key_name: str, secret: str) -> tuple[str, dict[str, str]]:
    spec = PROVIDER_KEY_SPECS[key_name]
    url = settings.proxy_base_url.rstrip("/") + "/models" if key_name == "PROXY_API_KEY" else str(spec["verify_url"])
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    pinned = tuple(spec.get("pinned_hosts") or ())
    if pinned and host not in pinned:
        raise ValueError(f"verify endpoint host is not pinned for {key_name}")
    validate_public_http_url(url)
    scheme = spec["auth_scheme"]
    if scheme in {"bearer", "proxy-models"}:
        headers = {"Authorization": f"Bearer {secret}"}
    elif scheme == "x-api-key":
        headers = {"x-api-key": secret}
    elif scheme == "basic-colon":
        headers = {"Authorization": "Basic " + base64.b64encode(secret.encode("utf-8")).decode("ascii")}
    else:
        raise ValueError(f"unsupported verify auth scheme: {scheme}")
    if key_name == "MONID_API_KEY":
        headers["X-Monid-Client"] = "ad-growth-credential-vault"
    return url, headers


def _record_verification(store_or_db_path: Any, key_name: str, status: str, detail: str) -> None:
    ensure_credential_vault_table(store_or_db_path)
    old = _row_map(_credential_row(store_or_db_path, key_name))
    with DB_WRITE_LOCK, _connect(store_or_db_path) as con:
        con.execute(f"DELETE FROM {TABLE_NAME} WHERE key_name=?", [key_name])
        con.execute(f"INSERT INTO {TABLE_NAME} VALUES (?,?,?,?,?,?,?,?)", [key_name, old["secret_ciphertext"], old["masked_preview"], old["updated_at"], old["updated_by"], status, _now(), detail[:240]])


async def verify_provider_key(store_or_db_path: Any, key_name: str, *, fetcher: FetchFn | None = None, allow_paid_probe: bool = False) -> dict[str, Any]:
    """Verify against the hard-pinned official read-only account endpoint; never raises for network failure."""
    fetcher = fetcher or safe_fetch_bytes
    if key_name not in PROVIDER_KEY_SPECS:
        raise ValueError(f"unknown provider key: {key_name}")
    secret = resolve_secret(store_or_db_path, key_name)
    if not secret:
        return {"key_name": key_name, "status": "UNCONFIGURED", "ok": False, "http_status": 0, "source": "unconfigured"}
    format_error = _format_error(key_name, secret)
    if format_error:
        result = {"key_name": key_name, "status": format_error, "ok": False, "http_status": 0, "source": credential_source(store_or_db_path, key_name)}
        _record_verification(store_or_db_path, key_name, result["status"], "deterministic format check failed")
        return result
    if key_name == "EXA_API_KEY":
        from ad_growth.exa_verify import verify_exa_key
        return await verify_exa_key(store_or_db_path, secret, fetcher=fetcher, allow_paid_probe=allow_paid_probe)
    try:
        url, headers = _verify_request(key_name, secret)
        body, _ = await fetcher(url, headers=headers, timeout_sec=6.0, max_bytes=256 * 1024, max_redirects=0)
        status, ok, http_status, detail = "VERIFIED_OK", True, 200, "official pinned endpoint accepted credentials"
        if key_name == "DATAFORSEO_API_KEY":
            try:
                api_code = int(json.loads(body.decode("utf-8")).get("status_code") or 0)
            except (ValueError, TypeError, UnicodeDecodeError):
                api_code = 0
            if api_code in {40100, 40101, 40300, 40301, 40302}:
                status, ok, detail = "AUTH_REJECTED_401_403", False, "official endpoint rejected credentials"
            elif api_code != 20000:
                status, ok, detail = "FORMAT_VALID_NETWORK_OFFLINE", False, f"official endpoint returned API status {api_code or 'invalid'}"
    except httpx.HTTPStatusError as exc:
        http_status = int(exc.response.status_code)
        if http_status in {401, 403}:
            status, ok, detail = "AUTH_REJECTED_401_403", False, "official endpoint rejected credentials"
        else:
            status, ok, detail = "FORMAT_VALID_NETWORK_OFFLINE", False, f"official endpoint returned HTTP {http_status}"
    except Exception as exc:
        status, ok, http_status, detail = "FORMAT_VALID_NETWORK_OFFLINE", False, 0, f"network unreachable ({type(exc).__name__})"
    _record_verification(store_or_db_path, key_name, status, detail)
    return {"key_name": key_name, "status": status, "ok": ok, "http_status": http_status, "source": credential_source(store_or_db_path, key_name), "checked_at": _now()}
