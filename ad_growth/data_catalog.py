"""Cross-border acquisition catalog: 7 scenarios x 24+ connectors with 2026-07 verified pricing.

Single source of truth shared by the embedded router console and the standalone /tools navigator.
Prices were measured live against the Monid directory (CLI 0.1.4); matrix/tiered models store the
entry tier and are refined at inspect time.
"""
from __future__ import annotations

from typing import Any

from ad_growth.credential_vault import credential_source, credential_sources_map, resolve_secret

SCENARIO_CATEGORIES: dict[str, str] = {
    "competitor_ads": "竞品广告库与常青素材",
    "social_video_voc": "长短视频字幕与母婴社区舆情",
    "landing_page_markdown": "独立站落地页与反爬 Markdown",
    "ecommerce_reviews_bsr": "电商评论 VoC、词报与 BSR",
    "serp_seo_geo": "搜索意图 SERP 与 AI 搜索可见度",
    "tech_pixel_b2b": "竞品像素探针与欧美商超买手建联",
    "first_party_truth": "第一方广告与真实订单直连",
}
PRICING_MODELS = ("FREE_QUOTA", "PER_CALL", "PER_RESULT", "PER_UNIT", "PER_UNIT_MATRIX", "TIERED", "MONTHLY_SUB")
PRICE_TRAP_RATIO_THRESHOLD = 8.0


def _c(cid: str, name: str, provider: str, scenario: str, tier: str, pricing: str, *,
       base: float = 0.0, per_result: float = 0.0, monthly: float = 0.0, qh: int = 0, qd: int = 0,
       pool: str = "", protocols: tuple = ("REST",), access: str = "monid_gateway", env: str = "",
       rank: int = 99, trap: bool = False, tip: str = "", snippet: str = "", p50: int = 0,
       monid_provider: str = "", monid_endpoint: str = "", alt_env: str = "") -> dict[str, Any]:
    return {
        "connector_id": cid, "name": name, "provider": provider, "scenario": scenario, "tier": tier,
        "pricing_model": pricing, "base_cost_usd": base, "per_result_cost_usd": per_result,
        "monthly_cost_usd": monthly, "free_quota_hourly": qh, "free_quota_daily": qd, "quota_pool_key": pool,
        "protocols": list(protocols), "access_path": access, "env_key_name": env, "alt_env_key_name": alt_env,
        "recommended_waterfall_rank": rank, "price_trap_warning": trap, "anti_burn_tip": tip,
        "mcp_or_cli_snippet": snippet, "typical_latency_p50_ms": p50,
        "monid_provider": monid_provider, "monid_endpoint": monid_endpoint,
    }


CONNECTORS: list[dict[str, Any]] = [
    # ---- competitor_ads ----
    _c("scrapecreators_fb_ads", "ScrapeCreators Meta Ad Library", "scrapecreators", "competitor_ads", "micro_cent", "PER_CALL", base=0.00188, rank=1, env="SCRAPECREATORS_API_KEY", access="direct_key", protocols=("REST",), tip="v4.5 雷达现役主路由;直连免中间商加价", snippet="curl -H 'x-api-key: $SCRAPECREATORS_API_KEY' 'https://api.scrapecreators.com/v1/facebook/adLibrary/search/ads?query=eufy&status=ACTIVE&country=US&trim=true'", p50=3000),
    _c("crawl4ai_meta_ads", "Crawl4AI Hosted Meta Ads Search", "crawl4ai", "competitor_ads", "micro_cent", "PER_CALL", base=0.00056, rank=2, env="MONID_API_KEY", tip="实测最廉 Meta 广告检索;经 Monid 网关免自建", snippet="monid run -p crawl4ai -e /meta-ads/search -i '{\"query\":\"eufy\"}'", monid_provider="crawl4ai", monid_endpoint="/meta-ads/search", p50=6000),
    _c("tikhub_ads", "TikHub TikTok Ads", "tikhub", "competitor_ads", "micro_cent", "PER_CALL", base=0.0015, rank=3, env="TIKHUB_API_KEY", access="direct_key", tip="TikTok 素材补充源,与 ScrapeCreators 互备", p50=4000),
    _c("apify_fb_ads_library", "Apify FB Ads Library Scraper", "apify", "competitor_ads", "micro_cent", "PER_RESULT", base=0.0, per_result=0.00075, rank=99, env="MONID_API_KEY", tip="按条计费,大批量时注意乘数", monid_provider="apify", monid_endpoint="/curious_coder/facebook-ads-library-scraper"),
    _c("meta_ad_library_eu", "Meta Ad Library EU Official", "meta", "competitor_ads", "free_zero", "FREE_QUOTA", rank=3, env="", access="direct_key", tip="欧盟全量官方免费,美区商业广告受限", protocols=("REST",)),
    _c("foreplay", "Foreplay 素材沉淀库", "foreplay", "competitor_ads", "subscription", "MONTHLY_SUB", monthly=49.0, rank=99, tip="仅当需要团队素材库协作时订阅"),
    _c("apify_entry_b", "Apify Entry-B Actors", "apify", "competitor_ads", "subscription", "MONTHLY_SUB", monthly=19.0, rank=3, env="APIFY_API_TOKEN", access="direct_key", tip="现有 Entry-B 兜底通道"),
    # ---- social_video_voc ----
    _c("tikhub_youtube_desc_harvester", "TikHub YouTube 简介与外链扒取", "tikhub", "social_video_voc", "micro_cent", "PER_CALL", base=0.0075, rank=99, env="TIKHUB_API_KEY", access="direct_key", tip="YouTube 横评简介折扣码与外链提取", snippet="curl -H 'Authorization: Bearer $TIKHUB_API_KEY' 'https://api.tikhub.io/api/v1/youtube/web/search_video?search_query=momcozy'", p50=2000),
    _c("monid_sft_youtube", "Monid SFT YouTube (字幕/搜索/评论)", "sft", "social_video_voc", "free_zero", "FREE_QUOTA", qh=50, qd=200, pool="sft_social", rank=1, env="MONID_API_KEY", tip="$0.00;六平台共享池 50/h+200/d,全 SFT 300/d;p50≈8s 需异步", snippet="monid run -p sft -e /free/youtube/transcript -i '{\"video\":\"https://youtu.be/xxx\"}'", monid_provider="sft", monid_endpoint="/free/youtube/transcript", p50=8000),
    _c("monid_sft_reddit", "Monid SFT Reddit (搜索/评论树)", "sft", "social_video_voc", "free_zero", "FREE_QUOTA", qh=50, qd=200, pool="sft_social", rank=1, env="MONID_API_KEY", tip="$0.00;与 YouTube 同一共享池,勿并行刷", snippet="monid run -p sft -e /free/reddit/search -i '{\"query\":\"wearable pump leak\"}'", monid_provider="sft", monid_endpoint="/free/reddit/search", p50=6000),
    _c("monid_sft_x_linkedin", "Monid SFT X/LinkedIn (帖子/职位)", "sft", "social_video_voc", "free_zero", "FREE_QUOTA", qh=50, qd=200, pool="sft_social", rank=99, env="MONID_API_KEY", tip="同共享池;社媒池紧张时禁用"),
    _c("anyapi_youtube_transcript", "AnyAPI YouTube Transcript", "anyapi", "social_video_voc", "micro_cent", "PER_UNIT_MATRIX", base=0.00051, rank=2, env="MONID_API_KEY", tip="多 route 变体自带 uptime/延迟标签,择优路由", monid_provider="anyapi", monid_endpoint="/youtube.video_transcript"),
    _c("crawl4ai_reddit", "Crawl4AI Reddit Search", "crawl4ai", "social_video_voc", "micro_cent", "TIERED", base=0.00028, rank=2, env="MONID_API_KEY", tip="阶梯计价,小批量最低价备选", monid_provider="crawl4ai", monid_endpoint="/reddit/search"),
    _c("everyinfra_reddit", "EveryInfra Reddit Search", "everyinfra", "social_video_voc", "micro_cent", "PER_RESULT", per_result=0.000792, rank=99, env="MONID_API_KEY", tip="近 30 天帖按条计费", monid_provider="everyinfra", monid_endpoint="/reddit/search"),
    _c("tikhub_social", "TikHub Social 全平台", "tikhub", "social_video_voc", "micro_cent", "PER_CALL", base=0.0015, rank=3, env="TIKHUB_API_KEY", access="direct_key", tip="池满后付费备选"),
    _c("local_yt_dlp", "本地 yt-dlp / RSS 自建", "local", "social_video_voc", "free_zero", "FREE_QUOTA", rank=3, env="", access="direct_key", tip="云服务器 IP 易被 YT 封禁,需代理;离线兜底"),
    _c("modash", "Modash 达人背调", "modash", "social_video_voc", "subscription", "MONTHLY_SUB", monthly=199.0, rank=99, tip="仅达人粉丝真伪深查时订阅"),
    # ---- landing_page_markdown ----
    _c("exa_contents_extract", "Exa.ai 落地页智能提取", "exa", "landing_page_markdown", "micro_cent", "PER_CALL", base=0.001, rank=99, env="EXA_API_KEY", access="direct_key", tip="反爬落地页首屏文本补齐;按页提取计费", snippet="curl -X POST -H 'x-api-key: $EXA_API_KEY' 'https://api.exa.ai/contents' -d '{\"urls\":[\"https://momcozy.com\"]}'", p50=1500),
    _c("adg_safe_static_probe", "AD-Growth Safe Static Probe (内置)", "ad_growth", "landing_page_markdown", "free_zero", "FREE_QUOTA", rank=1, env="", access="direct_key", tip="静态 Shopify 页 $0 直抓,safe_fetch_bytes 防 SSRF"),
    _c("mrscraper_markdown", "MrScraper Page-to-Markdown", "mrscraper", "landing_page_markdown", "micro_cent", "PER_CALL", base=0.001, rank=2, env="MONID_API_KEY", tip="实测最廉反爬 Markdown;纯净 markdown 喂宿主 LLM 即可", monid_provider="mrscraper", monid_endpoint="/scrape/markdown"),
    _c("firecrawl_scrape", "Firecrawl Pay-Per-Call", "firecrawl", "landing_page_markdown", "micro_cent", "TIERED", base=0.001, rank=2, env="MONID_API_KEY", alt_env="FIRECRAWL_API_KEY", tip="阶梯计价入门档 $0.001;经 Monid 免月租", monid_provider="firecrawl", monid_endpoint="/scrape"),
    _c("contextdev_markdown", "context.dev Pure Markdown", "context.dev", "landing_page_markdown", "micro_cent", "PER_UNIT", base=0.002, rank=3, env="MONID_API_KEY", tip="稳定但已被 mrscraper/firecrawl 半价击穿", monid_provider="context.dev", monid_endpoint="/web/scrape/markdown"),
    _c("crawl4ai_selfhosted", "Crawl4AI Self-Hosted", "crawl4ai", "landing_page_markdown", "free_zero", "FREE_QUOTA", rank=3, env="", access="direct_key", tip="自建容器 $0,运维成本高"),
    _c("ai_extractor_trap", "High-Cost AI Structured Extractor (反面基准)", "trap_reference", "landing_page_markdown", "micro_cent", "PER_UNIT", base=0.324, rank=99, trap=True, tip="反面教材:官方基准测试中 Agent 误选此类源两次烧 $24.62;你的宿主 LLM 本身就是提取器,绝不为 AI 结构化付溢价"),
    # ---- ecommerce_reviews_bsr ----
    _c("amazon_sp_api", "Amazon SP-API Official", "amazon", "ecommerce_reviews_bsr", "free_zero", "FREE_QUOTA", rank=1, env="", access="direct_key", tip="本品店铺官方免费直连"),
    _c("seller_central_csv", "Seller Central CSV 手工导出", "amazon", "ecommerce_reviews_bsr", "free_zero", "FREE_QUOTA", rank=1, env="", access="direct_key", tip="现有已打通通道"),
    _c("crawl4ai_amazon_reviews", "Crawl4AI Amazon Reviews", "crawl4ai", "ecommerce_reviews_bsr", "micro_cent", "PER_CALL", base=0.00138, rank=2, env="MONID_API_KEY", tip="竞品 1-2 星新差评按次最廉", monid_provider="crawl4ai", monid_endpoint="/amazon/reviews"),
    _c("anyapi_amazon_reviews", "AnyAPI Amazon Reviews", "anyapi", "ecommerce_reviews_bsr", "micro_cent", "PER_UNIT_MATRIX", base=0.0013, rank=99, env="MONID_API_KEY", tip="多 route 变体择优", monid_provider="anyapi", monid_endpoint="/amazon.reviews"),
    _c("everyinfra_amazon", "EveryInfra Amazon Reviews", "everyinfra", "ecommerce_reviews_bsr", "micro_cent", "PER_RESULT", per_result=0.001389, rank=99, env="MONID_API_KEY", monid_provider="everyinfra", monid_endpoint="/amazon/reviews"),
    _c("dataforseo_amazon", "DataForSEO Amazon Reviews", "dataforseo", "ecommerce_reviews_bsr", "micro_cent", "PER_RESULT", base=0.002, per_result=0.001, rank=99, env="DATAFORSEO_API_KEY", access="direct_key", tip="基础费+按条,大批量精算"),
    _c("keepa", "Keepa API 历史曲线", "keepa", "ecommerce_reviews_bsr", "subscription", "MONTHLY_SUB", monthly=22.0, rank=3, tip="多年价格/BSR 曲线不可替代,按需订阅"),
    _c("everyinfra_tiktok_shop", "EveryInfra TikTok Shop 商品", "everyinfra", "ecommerce_reviews_bsr", "micro_cent", "PER_RESULT", per_result=0.000806, rank=2, env="MONID_API_KEY", tip="母婴 TikTok Shop 主战场货盘情报", monid_provider="everyinfra", monid_endpoint="/tiktok/shop_products"),
    # ---- serp_seo_geo ----
    _c("exa_semantic_search", "Exa.ai 语义与外链检索", "exa", "serp_seo_geo", "micro_cent", "PER_CALL", base=0.007, rank=99, env="EXA_API_KEY", access="direct_key", tip="近 90 天欧美母婴导购文与外链雷达", snippet="curl -X POST -H 'x-api-key: $EXA_API_KEY' 'https://api.exa.ai/search' -d '{\"query\":\"wearable pump review\",\"type\":\"auto\"}'", p50=1200),
    _c("monid_paid_google_serp", "Monid 0-Markup Google Paid SERP", "monid", "serp_seo_geo", "micro_cent", "PER_CALL", base=0.00015, rank=99, env="MONID_API_KEY", tip="0-Markup Google Paid 广告位检索", snippet="monid run -p litescrape -e /google/serp -i '{\"query\":\"momcozy\",\"search_type\":\"paid\"}'", monid_provider="litescrape", monid_endpoint="/google/serp", p50=2500),
    _c("litescrape_serp", "Litescrape Google SERP", "litescrape", "serp_seo_geo", "micro_cent", "PER_CALL", base=0.00015, rank=1, env="MONID_API_KEY", alt_env="LITESCRAPE_API_KEY", tip="$1 跑 6666 次;全系 flat 价", monid_provider="litescrape", monid_endpoint="/google/serp"),
    _c("litescrape_shopify", "Litescrape Shopify Products", "litescrape", "serp_seo_geo", "micro_cent", "PER_CALL", base=0.00015, rank=1, env="MONID_API_KEY", alt_env="LITESCRAPE_API_KEY", tip="独立站竞品货盘分页抓取,跨境高相关", monid_provider="litescrape", monid_endpoint="/shopify/products"),
    _c("crawl4ai_serp", "Crawl4AI Web SERP", "crawl4ai", "serp_seo_geo", "micro_cent", "PER_UNIT", base=0.00043, rank=2, env="MONID_API_KEY", monid_provider="crawl4ai", monid_endpoint="/web/serp"),
    _c("google_search_console", "Google Search Console", "google", "serp_seo_geo", "free_zero", "FREE_QUOTA", rank=1, env="", access="direct_key", tip="本品 $0 官方"),
    _c("ahrefs_domain_rating", "Ahrefs DR/外链 (经 Monid 拆零)", "ahrefs", "serp_seo_geo", "micro_cent", "PER_RESULT", per_result=0.00129, rank=2, env="MONID_API_KEY", tip="免 $129/月 订阅;refdomains $0.00387/anchors $0.005805", monid_provider="ahrefs", monid_endpoint="/site-explorer/domain-rating"),
    _c("tavily_exa", "Tavily / Exa 搜索", "tavily", "serp_seo_geo", "micro_cent", "PER_CALL", base=0.007, rank=99, env="", tip="每月 1000 次免费额度先用完"),
    _c("dataforseo_serp", "DataForSEO SERP", "dataforseo", "serp_seo_geo", "micro_cent", "PER_CALL", base=0.0024, rank=99, env="DATAFORSEO_API_KEY", access="direct_key"),
    # ---- tech_pixel_b2b ----
    _c("adg_pixel_probe", "AD-Growth HTML Pixel Probe (内置)", "ad_growth", "tech_pixel_b2b", "free_zero", "FREE_QUOTA", rank=1, env="", access="direct_key", tip="$0 正则扫描 fbq/ttq/gtag/Klarna 特征"),
    _c("everyinfra_people", "EveryInfra 领英人员块", "everyinfra", "tech_pixel_b2b", "micro_cent", "PER_RESULT", per_result=0.000792, rank=2, env="MONID_API_KEY", tip="欧美商超买手/PR 建联按条", monid_provider="everyinfra", monid_endpoint="/linkedin/people"),
    _c("apollo_leads", "Apollo Pay-Per-Lead", "apollo", "tech_pixel_b2b", "micro_cent", "PER_RESULT", per_result=0.02, rank=99, env="MONID_API_KEY", tip="买手邮箱按条贵,少量精准用"),
    # ---- first_party_truth ----
    _c("meta_marketing_api", "Meta Marketing API (只读)", "meta", "first_party_truth", "free_zero", "FREE_QUOTA", rank=1, env="", access="direct_key", tip="v5.0 替代手动 CSV 方向"),
    _c("shopify_admin_api", "Shopify Admin GraphQL", "shopify", "first_party_truth", "free_zero", "FREE_QUOTA", rank=1, env="", access="direct_key", tip="真实净单与退款 $0"),
    _c("tiktok_business_api", "TikTok Business API", "tiktok", "first_party_truth", "free_zero", "FREE_QUOTA", rank=1, env="", access="direct_key", tip="官方一级直连最安全"),
]


def list_connectors(scenario: str = "all", tier: str = "all", store: Any = None) -> list[dict[str, Any]]:
    out = []
    sources = credential_sources_map(store)
    for conn in CONNECTORS:
        if scenario not in ("", "all") and conn["scenario"] != scenario:
            continue
        if tier not in ("", "all") and conn["tier"] != tier:
            continue
        row = dict(conn)
        row["is_configured"] = connector_is_configured(conn, store)
        row["config_source"] = _connector_config_source(conn, sources)
        row["scenario_label"] = SCENARIO_CATEGORIES.get(conn["scenario"], conn["scenario"])
        out.append(row)
    return out


def _connector_config_source(conn: dict[str, Any], sources: dict[str, str] | None = None) -> str:
    if conn["provider"] in {"ad_growth", "local", "amazon", "meta", "shopify", "google"} and not conn["env_key_name"]:
        return "builtin_free"
    keys = [x for x in (conn.get("alt_env_key_name"), conn.get("env_key_name")) if x]
    if not keys:
        return "unconfigured"
    source_map = sources or credential_sources_map(None)
    states = [source_map.get(key, "unconfigured") for key in keys]
    return "web_vault" if "web_vault" in states else ("env" if "env" in states else "unconfigured")


def connector_config_source(conn: dict[str, Any], store: Any = None) -> str:
    return _connector_config_source(conn, credential_sources_map(store) if store is not None else None)


def connector_is_configured(conn: dict[str, Any], store: Any = None) -> bool:
    if conn["provider"] in {"ad_growth", "local", "amazon", "meta", "shopify", "google"} and not conn["env_key_name"]:
        return True
    return bool(any(resolve_secret(store, key) for key in (conn.get("alt_env_key_name"), conn.get("env_key_name")) if key))


def get_connector(connector_id: str) -> dict[str, Any] | None:
    for conn in CONNECTORS:
        if conn["connector_id"] == connector_id:
            return dict(conn)
    return None


def estimate_data_api_cost(conn: dict[str, Any], planned_calls: int = 10, expected_results_per_call: int = 20) -> float:
    """Estimate USD for a batch across all six pricing models (entry tier for TIERED/MATRIX)."""
    model = conn["pricing_model"]
    calls = max(1, int(planned_calls or 1))
    if model in ("FREE_QUOTA",):
        return 0.0
    if model == "PER_CALL":
        return round(calls * float(conn["base_cost_usd"]), 6)
    if model == "PER_RESULT":
        return round(calls * float(conn["base_cost_usd"]) + calls * max(1, expected_results_per_call) * float(conn["per_result_cost_usd"]), 6)
    if model in ("PER_UNIT", "PER_UNIT_MATRIX", "TIERED"):
        return round(calls * float(conn["base_cost_usd"]), 6)
    if model == "MONTHLY_SUB":
        return round(float(conn["monthly_cost_usd"]) / 30.0, 6)
    return round(calls * float(conn["base_cost_usd"]), 6)


def cheapest_paid_unit_price(scenario: str) -> float:
    prices = [c["base_cost_usd"] or c["per_result_cost_usd"] for c in CONNECTORS if c["scenario"] == scenario and c["tier"] == "micro_cent" and not c["price_trap_warning"]]
    positives = [p for p in prices if p and p > 0]
    return min(positives) if positives else 0.0


def price_trap_ratio(conn: dict[str, Any]) -> float:
    if conn["tier"] != "micro_cent":
        return 0.0
    cheapest = cheapest_paid_unit_price(conn["scenario"])
    own = float(conn["base_cost_usd"] or conn["per_result_cost_usd"] or 0.0)
    return round(own / cheapest, 1) if cheapest > 0 and own > 0 else 0.0


def calculate_acquisition_cost_comparison(ads_count: int = 400, lp_pages: int = 40, yt_videos: int = 20, reddit_threads: int = 15, amazon_reviews: int = 200) -> dict[str, Any]:
    """Three-strategy bill comparison with honest host-LLM token cost disclosure."""
    saas = {"foreplay": 49.0, "ahrefs": 129.0, "firecrawl_hobby": 19.0, "review_saas": 199.0}
    saas_monthly = round(sum(saas.values()), 2)
    trap_lp = round(lp_pages * 0.324, 4)
    trap_transcript = round(yt_videos * 0.005 + reddit_threads * 0.003, 4)
    trap_reviews = round(amazon_reviews * 0.003, 4)
    trap_total = round(trap_lp + trap_transcript + trap_reviews, 4)
    wf_ads = round(ads_count * 0.00056, 4)
    wf_lp = round(lp_pages * 0.001, 4)
    wf_reviews = round(amazon_reviews * 0.001389, 4)
    wf_social = 0.0
    wf_data_api = round(wf_ads + wf_lp + wf_reviews + wf_social, 4)
    tokens = (ads_count * 60 + lp_pages * 3000 + yt_videos * 4000 + reddit_threads * 2500 + amazon_reviews * 120)
    llm_cost = round(tokens / 1_000_000 * 0.15, 4)
    return {
        "inputs": {"ads_count": ads_count, "lp_pages": lp_pages, "yt_videos": yt_videos, "reddit_threads": reddit_threads, "amazon_reviews": amazon_reviews},
        "traditional_saas_bundle_monthly_usd": saas_monthly,
        "traditional_saas_breakdown": saas,
        "naive_agent_trap_cost_usd": trap_total,
        "naive_agent_trap_breakdown": {"ai_extractor_0_324_per_page": trap_lp, "paid_transcript_full_price": trap_transcript, "per_result_review_api": trap_reviews},
        "ad_growth_waterfall_optimal": {
            "data_api_cost_usd": wf_data_api,
            "estimated_host_llm_cost_usd": llm_cost,
            "total_cost_usd": round(wf_data_api + llm_cost, 4),
            "breakdown": {"competitor_ads_crawl4ai": wf_ads, "lp_markdown_mrscraper": wf_lp, "amazon_reviews": wf_reviews, "youtube_reddit_sft_free_quota": wf_social},
            "llm_cost_note": "宿主 LLM 读数 Token 成本通常是抓取费的 8-20 倍,两级漏斗过滤废片比压抓取价更重要",
        },
        "savings_vs_saas_pct": round((1 - (wf_data_api + llm_cost) / max(saas_monthly, 0.01)) * 100, 1),
        "savings_vs_trap_pct": round((1 - (wf_data_api + llm_cost) / max(trap_total, 0.01)) * 100, 1),
    }
