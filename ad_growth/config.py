import ipaddress
import os
import re
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


def _validate_public_origin(value: str) -> str:
    message = "APP_PUBLIC_ORIGIN must be an HTTPS origin with only a host and optional port (1-65535)"
    # Full matching rejects controls and URL suffixes before any parser can discard them.
    match = re.fullmatch(r"https://(?P<host>\[[0-9a-f:.]+\]|[a-z0-9.-]+)(?::(?P<port>[0-9]+))?", value, re.IGNORECASE | re.ASCII)
    if match is None:
        raise ValueError(message)
    host, port = match.group("host", "port")
    try:
        if host.startswith("["):
            host = f"[{ipaddress.IPv6Address(host[1:-1])}]"
        elif re.fullmatch(r"[0-9.]+", host):
            host = str(ipaddress.IPv4Address(host))
        else:
            if len(host) > 253 or any(
                not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label, re.IGNORECASE | re.ASCII)
                for label in host.rstrip(".").split(".")
            ) or host.endswith(".."):
                raise ValueError(message)
            host = host.lower()
        if port is not None and not 1 <= int(port) <= 65535:
            raise ValueError(message)
    except ValueError:
        raise ValueError(message) from None
    return f"https://{host}" + (f":{int(port)}" if port is not None else "")


@dataclass
class Settings:
    app_public_origin: str = field(default_factory=lambda: os.getenv("APP_PUBLIC_ORIGIN", "https://aigc.sagegogo.com"))
    proxy_base_url: str = os.getenv("PROXY_BASE_URL", "https://api.openai.com/v1")
    proxy_api_key: str = os.getenv("PROXY_API_KEY", "").strip()
    classifier_model: str = os.getenv("CLASSIFIER_MODEL", "gemini-2.5-flash-lite")
    vision_model: str = os.getenv("VISION_MODEL", "gemini-2.5-flash")
    audio_transcribe_model: str = os.getenv("AUDIO_TRANSCRIBE_MODEL", "whisper-1")
    max_concurrency: int = int(os.getenv("MAX_CONCURRENCY", "50"))
    monid_api_key: str = os.getenv("MONID_API_KEY", "").strip()
    monid_api_base: str = os.getenv("MONID_API_BASE", "https://api.monid.ai").rstrip("/")
    monid_serp_provider: str = os.getenv("MONID_SERP_PROVIDER", "").strip()
    monid_serp_endpoint: str = os.getenv("MONID_SERP_ENDPOINT", "").strip()
    monid_serp_input_json: str = os.getenv("MONID_SERP_INPUT_JSON", "").strip()
    allow_monid_paid_wallet: bool = os.getenv("ALLOW_MONID_PAID_WALLET", "false").lower() == "true"
    exa_api_key: str = os.getenv("EXA_API_KEY", "").strip()
    exa_api_base: str = os.getenv("EXA_API_BASE", "https://api.exa.ai").rstrip("/")
    data_hub_per_run_cap_usd: float = float(os.getenv("DATA_HUB_PER_RUN_CAP_USD", "0.50"))
    data_hub_daily_cap_usd: float = float(os.getenv("DATA_HUB_DAILY_CAP_USD", "5.00"))
    input_cost_per_1m: float = float(os.getenv("INPUT_COST_PER_1M", "0.075"))
    output_cost_per_1m: float = float(os.getenv("OUTPUT_COST_PER_1M", "0.30"))
    apify_api_token: str = os.getenv("APIFY_API_TOKEN", "").strip()
    scrapecreators_api_key: str = os.getenv("SCRAPECREATORS_API_KEY", "").strip()
    tikhub_api_key: str = os.getenv("TIKHUB_API_KEY", "").strip()
    firecrawl_api_key: str = os.getenv("FIRECRAWL_API_KEY", "").strip()
    dataforseo_api_key: str = os.getenv("DATAFORSEO_API_KEY", "").strip()
    litescrape_api_key: str = os.getenv("LITESCRAPE_API_KEY", "").strip()
    skill_discovery_token: str = os.getenv("SKILL_DISCOVERY_TOKEN", "").strip()
    live_lp_fetch: bool = os.getenv("LIVE_LP_FETCH", "false").lower() == "true"
    duckdb_path: str = os.getenv("DUCKDB_PATH", "data/ad_growth.duckdb")
    enable_multimodal_enrich: bool = os.getenv("ENABLE_MULTIMODAL_ENRICH", "true").lower() == "true"
    multimodal_cache_dir: str = os.getenv("MULTIMODAL_CACHE_DIR", "data/mm_cache")
    feishu_webhook_url: str = os.getenv("FEISHU_WEBHOOK_URL", "").strip()
    feishu_secret: str = os.getenv("FEISHU_SECRET", "").strip()
    dingtalk_webhook_url: str = os.getenv("DINGTALK_WEBHOOK_URL", "").strip()
    dingtalk_secret: str = os.getenv("DINGTALK_SECRET", "").strip()
    auto_notify_on_batch: bool = os.getenv("AUTO_NOTIFY_ON_BATCH", "false").lower() == "true"

    # Cross-Repo AD-Agent Staging Bridge Settings
    ad_agent_repo_path: str = os.getenv("AD_AGENT_REPO_PATH", "").strip()
    ad_agent_auto_discover: bool = os.getenv("AD_AGENT_AUTO_DISCOVER", "true").lower() == "true"
    ad_agent_staging_subdir: str = os.getenv("AD_AGENT_STAGING_SUBDIR", "staging/ad-growth").strip()
    ad_agent_python_bin: str = os.getenv("AD_AGENT_PYTHON_BIN", "").strip()
    ad_agent_run_kb_audit: bool = os.getenv("AD_AGENT_RUN_KB_AUDIT", "true").lower() == "true"
    ad_agent_audit_args: str = os.getenv("AD_AGENT_AUDIT_ARGS", "").strip()
    ad_agent_audit_timeout_sec: int = int(os.getenv("AD_AGENT_AUDIT_TIMEOUT_SEC", "30"))
    ad_agent_fallback_staging_dir: str = os.getenv("AD_AGENT_FALLBACK_STAGING_DIR", "data/ad_agent_staging").strip()
    ad_agent_github_token: str = os.getenv("AD_AGENT_GITHUB_TOKEN", "").strip()
    ad_agent_github_repo: str = os.getenv("AD_AGENT_GITHUB_REPO", "").strip()
    ad_agent_github_base_branch: str = os.getenv("AD_AGENT_GITHUB_BASE_BRANCH", "main").strip()

    def __post_init__(self) -> None:
        self.app_public_origin = _validate_public_origin(self.app_public_origin)

    @property
    def has_live_llm(self) -> bool:
        return bool(self.proxy_api_key and not self.proxy_api_key.startswith("your-"))


settings = Settings()
