"""Brand Guard v6.0 rules: 9-market 3-tier patrol matrix, Momcozy 7 active affiliate networks
with Sub-ID + stolen display-banner laundering detection, and Stage-1 zero-click verified-payer triage.
"""
from __future__ import annotations

import re
import urllib.parse
from typing import Any

from ad_growth.brand_bidding_guard import COMPETITOR_DOMAINS, OFFICIAL_WHITELIST_DOMAINS, _amazon_official, _looks_like_momcozy, estimate_commission_bleed
from ad_growth.category_projects import is_verified_official_payer
from ad_growth.redirect_uncloaker import _domain_matches, _first, _host, _path_code, _query, extract_affiliate_fingerprint, registrable_domain, static_unwrap_url

NINE_MARKETS: tuple[str, ...] = ("US", "UK", "DE", "FR", "CA", "AU", "PL", "IT", "ES")
MOMCOZY_7_NETWORKS: tuple[str, ...] = ("Impact", "Awin", "CJ", "Rakuten", "Webgains", "Fosho", "Recomsale")
_MARKET_ALIASES: dict[str, str] = {"GB": "UK", "GREAT_BRITAIN": "UK", "USA": "US"}


def _mkt(market: str, tier: str, label: str, gl: str, hl: str, domain: str, cur: str, factor: float, night: bool, cadence: str, windows: list[str]) -> dict[str, Any]:
    return {"market": market, "tier": tier, "label": label, "gl": gl, "hl": hl, "google_domain": domain, "currency": cur, "market_factor": factor, "night_weekend_boost": night, "cadence": cadence, "windows": windows}


MARKET_PATROL_CONFIG: dict[str, dict[str, Any]] = {
    "US": _mkt("US", "T0", "美国", "us", "en", "google.com", "USD", 1.00, True, "每4h高频+夜间/周末防偷投加巡", ["09:00-18:00 ET 日间主窗", "22:00-03:00 ET 夜间偷投窗", "周六/周日 全天高频窗"]),
    "UK": _mkt("UK", "T1", "英国", "uk", "en", "google.co.uk", "GBP", 0.52, True, "每日3次主力巡检", ["08:30 GMT", "14:30 GMT", "21:30 GMT"]),
    "DE": _mkt("DE", "T1", "德国", "de", "de", "google.de", "EUR", 0.48, True, "每日3次主力巡检", ["08:30 CET", "14:30 CET", "21:30 CET"]),
    "FR": _mkt("FR", "T1", "法国", "fr", "fr", "google.fr", "EUR", 0.40, False, "每日3次主力巡检", ["09:00 CET", "15:00 CET", "21:00 CET"]),
    "CA": _mkt("CA", "T1", "加拿大", "ca", "en", "google.ca", "CAD", 0.36, False, "每日3次主力巡检", ["09:30 ET", "15:30 ET", "21:30 ET"]),
    "AU": _mkt("AU", "T2", "澳大利亚", "au", "en", "google.com.au", "AUD", 0.28, False, "每日2次长尾巡检", ["10:00 AEST", "20:30 AEST"]),
    "PL": _mkt("PL", "T2", "波兰", "pl", "pl", "google.pl", "PLN", 0.22, False, "每日2次本土语巡检", ["09:30 CET", "20:00 CET"]),
    "IT": _mkt("IT", "T2", "意大利", "it", "it", "google.it", "EUR", 0.26, False, "每日2次本土语巡检", ["09:30 CET", "20:30 CET"]),
    "ES": _mkt("ES", "T2", "西班牙", "es", "es", "google.es", "EUR", 0.25, False, "每日2次本土语巡检", ["10:00 CET", "21:00 CET"]),
}

_BANNER_CONTENT_RX = re.compile(r"(?:\b\d{2,4}\s*[*xX×]\s*\d{2,4}\b|\.(?:jpg|jpeg|png|gif|webp)(?:_|$)|\bbanner\b)", re.I)
_CREATIVE_TAIL_ID_RX = re.compile(r"(?:_|-)(\d{4,12})(?:$|[?#&])")
_PRICE_NUM_RX = re.compile(r"([0-9]+(?:[.,][0-9]{1,2})?)")


def normalize_market_code(raw: str) -> str:
    code = _MARKET_ALIASES.get(str(raw or "US").strip().upper(), str(raw or "US").strip().upper())
    if code not in MARKET_PATROL_CONFIG:
        raise ValueError(f"market 必须属于 9 国巡检范围: {', '.join(NINE_MARKETS)}")
    return code


def get_market_patrol_spec(market: str) -> dict[str, Any]:
    return dict(MARKET_PATROL_CONFIG[normalize_market_code(market)])


def list_9market_patrol_matrix() -> list[dict[str, Any]]:
    return [dict(MARKET_PATROL_CONFIG[m]) for m in NINE_MARKETS]


def _detect_banner_misuse(utm_content: str, fallback_creative: str = "") -> tuple[bool, str]:
    text = urllib.parse.unquote(str(utm_content or "")).strip()
    if not text or not _BANNER_CONTENT_RX.search(text):
        return False, fallback_creative
    match = _CREATIVE_TAIL_ID_RX.search(text)
    return True, (match.group(1) if match else fallback_creative)


def extract_v6_affiliate_fingerprint(url: str, hop_index: int = 0) -> dict[str, Any]:
    """Extract Momcozy 7-network identity, Sub-ID triple, click_ref, gad_campaignid & banner laundering."""
    empty = {
        "is_affiliate": False, "network": "", "publisher_id": "", "sub_id": "", "parent_account_protected": False,
        "click_ref": "", "gad_campaign_id": "", "paid_search_signal": False, "banner_misuse_detected": False,
        "creative_id": "", "raw_utm_content": "", "matched_hop_index": -1, "matched_param": "",
    }
    if not url:
        return empty
    split = urllib.parse.urlsplit(url)
    host, path, query = (split.hostname or "").lower(), split.path or "", _query(url)
    paid_signal = bool(_first(query, "gad_source", "gclid", "gbraid", "wbraid", "msclkid")[1])
    gad_campaign = _first(query, "gad_campaignid", "gad_campaign_id")[1]
    utm_source = _first(query, "utm_source")[1].lower()
    utm_campaign, utm_content = _first(query, "utm_campaign")[1], _first(query, "utm_content")[1]
    sub_id = _first(query, "sub_id", "subid", "subid1", "subid2", "sharedid", "aff_sub", "sid", "u1", "source_id")[1]
    network, pub_id, click_ref, creative_id, matched = "", "", "", "", ""

    if any(_domain_matches(host, d) for d in ("pxf.io", "ojrq.net", "evyy.net", "sjv.io", "impact.com")) or utm_source.startswith("impact") or _first(query, "im_ref", "irclickid", "irgwc")[0]:
        network = "Impact"
        parts = [p for p in path.split("/") if p]
        pub_id = _path_code(path, "/c") or utm_campaign or _first(query, "mpid", "irpid", "pub_id")[1]
        click_ref = _first(query, "im_ref", "irclickid")[1]
        creative_id = _first(query, "adid", "creative_id")[1] or (parts[2] if len(parts) >= 3 and parts[0].lower() == "c" else "")
        matched = "utm_source_impact" if utm_source.startswith("impact") else (_first(query, "im_ref", "irclickid", "irgwc")[0] or "impact_domain")
    elif _domain_matches(host, "track.webgains.com") or _domain_matches(host, "webgains.com") or utm_source.startswith("webgains") or _first(query, "wgcampaignid", "wgprogramid")[0]:
        network = "Webgains"
        pub_id = _first(query, "wgcampaignid", "wgp", "pub_id")[1] or utm_campaign
        click_ref = _first(query, "clickref", "wgclickref")[1]
        sub_id = sub_id or click_ref
        matched = _first(query, "wgcampaignid", "clickref")[0] or "webgains_domain"
    elif "fosho" in host or utm_source.startswith("fosho") or _first(query, "fosho_id", "foshoref")[0]:
        network = "Fosho"
        pub_id = _first(query, "aff_id", "pub_id", "publisher_id", "uid")[1] or utm_campaign
        click_ref = _first(query, "foshoref", "click_id")[1]
        matched = "utm_source_fosho" if utm_source.startswith("fosho") else "fosho_tracking"
    elif "recomsale" in host or utm_source.startswith("recomsale") or _first(query, "rc_ref", "recomsale_id")[0]:
        network = "Recomsale"
        pub_id = _first(query, "pub_id", "aff_id", "publisher_id", "uid")[1] or utm_campaign
        click_ref = _first(query, "rc_ref", "click_id")[1]
        matched = "utm_source_recomsale" if utm_source.startswith("recomsale") else "recomsale_tracking"
    elif _domain_matches(host, "awin1.com") or _domain_matches(host, "zenaps.com") or utm_source.startswith("awin") or _first(query, "awinaffid", "awc")[0]:
        network, awc = "Awin", _first(query, "awc")[1]
        awc_parts = awc.split("_") if awc else []
        pub_id = _first(query, "awinaffid", "p")[1] or (awc_parts[1] if len(awc_parts) >= 2 else "") or utm_campaign
        sub_id = sub_id or _first(query, "clickref", "clickref2")[1]
        click_ref = awc or _first(query, "clickref")[1]
        matched = _first(query, "awinaffid", "awc")[0] or "awin_tracking"
    elif any(_domain_matches(host, d) for d in ("anrdoezrs.net", "dpbolvw.net", "tkqlhce.com", "jdoqocy.com", "kqzyfj.com")) or utm_source.startswith("cj") or "cjevent" in query:
        network, m_cj = "CJ", re.search(r"(?:click|lk)-(\d+)(?:-(\d+))?", path)
        pub_id = (m_cj.group(1) if m_cj else "") or _first(query, "pid", "pub_id")[1] or utm_campaign
        creative_id = (m_cj.group(2) if m_cj and m_cj.group(2) else "") or _first(query, "aid")[1]
        click_ref, matched = _first(query, "cjevent")[1], ("cjevent" if "cjevent" in query else "cj_tracking")
    elif _domain_matches(host, "click.linksynergy.com") or "linksynergy" in host or utm_source.startswith("rakuten") or _first(query, "raneaid", "ransiteid")[0]:
        network = "Rakuten"
        pub_id = _first(query, "raneaid", "id", "pub_id")[1] or utm_campaign
        click_ref = _first(query, "ransiteid")[1]
        matched = _first(query, "raneaid", "ransiteid", "id")[0] or "rakuten_tracking"
    else:
        legacy = extract_affiliate_fingerprint(url, hop_index=hop_index)
        if legacy["is_affiliate"]:
            network = "CJ" if legacy["network"] == "CJ Affiliate" else legacy["network"]
            pub_id = legacy["publisher_id"] or legacy["associate_tag"]
            sub_id, matched = sub_id or legacy["sub_id"], legacy["matched_param"]

    banner_misuse, parsed_creative = _detect_banner_misuse(utm_content, creative_id)
    if not network:
        return {**empty, "gad_campaign_id": gad_campaign, "paid_search_signal": paid_signal, "banner_misuse_detected": banner_misuse, "creative_id": parsed_creative, "raw_utm_content": utm_content}
    return {
        "is_affiliate": True, "network": network, "publisher_id": pub_id, "sub_id": sub_id,
        "parent_account_protected": bool(sub_id), "click_ref": click_ref, "gad_campaign_id": gad_campaign,
        "paid_search_signal": paid_signal, "banner_misuse_detected": banner_misuse,
        "creative_id": parsed_creative, "raw_utm_content": utm_content,
        "matched_hop_index": hop_index, "matched_param": matched,
    }


def scan_v6_fingerprint_chain(urls: list[str]) -> dict[str, Any]:
    """Merge affiliate fingerprint + paid-search gad_campaignid + banner-misuse signals across all hops."""
    expanded: list[str] = []
    for raw in urls:
        for candidate in ([raw] + static_unwrap_url(raw or "")):
            if candidate and candidate not in expanded:
                expanded.append(candidate)
    best: dict[str, Any] | None = None
    paid_sig, gad_cid, click_ref, banner_flag, creative_id, raw_content, sub_val = False, "", "", False, "", "", ""
    for idx, candidate in enumerate(expanded):
        fp = extract_v6_affiliate_fingerprint(candidate, hop_index=idx)
        paid_sig = paid_sig or fp["paid_search_signal"]
        gad_cid = gad_cid or fp["gad_campaign_id"]
        click_ref = click_ref or fp["click_ref"]
        banner_flag = banner_flag or fp["banner_misuse_detected"]
        creative_id = creative_id or fp["creative_id"]
        raw_content = raw_content or fp["raw_utm_content"]
        sub_val = sub_val or fp["sub_id"]
        if fp["is_affiliate"] and (best is None or (not best["publisher_id"] and fp["publisher_id"])):
            best = dict(fp)
    if best is None:
        base = extract_v6_affiliate_fingerprint("", 0)
        base.update({"paid_search_signal": paid_sig, "gad_campaign_id": gad_cid, "click_ref": click_ref, "banner_misuse_detected": banner_flag, "creative_id": creative_id, "raw_utm_content": raw_content})
        return base
    merged_sub = best["sub_id"] or sub_val
    best.update({
        "sub_id": merged_sub, "parent_account_protected": bool(merged_sub), "paid_search_signal": paid_sig,
        "gad_campaign_id": best["gad_campaign_id"] or gad_cid, "click_ref": best["click_ref"] or click_ref,
        "banner_misuse_detected": banner_flag, "creative_id": best["creative_id"] or creative_id,
        "raw_utm_content": best["raw_utm_content"] or raw_content,
    })
    return best


def _authorized_retail_surface(domain: str, url: str) -> bool:
    return any(_domain_matches(domain, d) or registrable_domain(domain) == d for ds in OFFICIAL_WHITELIST_DOMAINS.values() for d in ds) or _amazon_official(url)


def _price_anomaly_note(price_text: str, benchmark_usd: float = 0.0) -> str:
    if not price_text:
        return ""
    m = _PRICE_NUM_RX.search(str(price_text).replace(",", ""))
    if not m or benchmark_usd <= 0:
        return f"标价 {price_text}"
    ratio = float(m.group(1)) / benchmark_usd
    if ratio >= 1.25:
        return f"标价 {price_text}（高于官方基准 ${benchmark_usd:.0f} 达 {round((ratio - 1) * 100)}%，跨境倒卖加价）"
    if ratio <= 0.78:
        return f"标价 {price_text}（低于官方基准 ${benchmark_usd:.0f} 达 {round((1 - ratio) * 100)}%，渠道破价倾销）"
    return f"标价 {price_text}"


def triage_serp_ad_zero_click(store: Any, row: dict[str, Any]) -> dict[str, Any]:
    """Stage-1 Zero-Click Verified Payer & Shopping Card Triage (avoids self-clicking official Momcozy ads)."""
    market = normalize_market_code(str(row.get("market") or "US"))
    spec = MARKET_PATROL_CONFIG[market]
    keyword = str(row.get("keyword") or "momcozy").strip()
    slot_type = str(row.get("ad_slot_type") or "text_ad").strip().lower()
    ad_url = str(row.get("ad_url") or row.get("url") or "").strip()
    display_raw = str(row.get("display_domain") or row.get("display_url") or ad_url).strip()
    display_host = _host(display_raw) or registrable_domain(display_raw)
    reg_domain = registrable_domain(display_host or ad_url)
    headline = str(row.get("headline") or row.get("title") or "").strip()
    payer_name = str(row.get("verified_payer_name") or row.get("seller_name") or "").strip()
    payer_country = str(row.get("verified_payer_country") or "").strip()
    platform = str(row.get("platform") or "GOOGLE_ADS").strip().upper()
    price_note = _price_anomaly_note(str(row.get("price_text") or "").strip(), float(row.get("benchmark_price_usd") or 0.0))

    fp = scan_v6_fingerprint_chain([ad_url]) if ad_url else extract_v6_affiliate_fingerprint("")
    payer_ok = bool(payer_name and is_verified_official_payer(payer_name, platform=platform, domain=reg_domain or "momcozy.com", store=store))
    impersonates = _looks_like_momcozy(display_host) or ("momcozy" in headline.lower() and any(w in headline.lower() for w in ("official", "store", "官网", "旗舰")))
    base_bleed = float(estimate_commission_bleed(keyword, "GB" if market == "UK" else market, row.get("position", 1))["est_monthly_commission_bleed_usd"])
    est_bleed = round(base_bleed * (spec["market_factor"] / (1.0 if market == "US" else max(0.35, spec["market_factor"]))), 2)

    def _out(verdict: str, sev: str, label: str, zero_flag: bool, stage2: bool, verified: bool, bleed_val: float, reason: str) -> dict[str, Any]:
        return {
            "triage_verdict": verdict, "severity": sev, "violation_label": label, "zero_click_flagged": zero_flag,
            "needs_stage2_uncloak": stage2, "official_payer_verified": verified, "market": market, "market_spec": spec,
            "display_domain": reg_domain or display_host, "price_anomaly_note": price_note if slot_type == "shopping_card" else "",
            "fingerprint": fp, "est_monthly_bleed_usd": bleed_val, "triage_reason": reason,
        }

    if slot_type == "shopping_card":
        if not (payer_ok or (_authorized_retail_surface(reg_domain, ad_url) and not payer_name)):
            return _out("P1_UNAUTHORIZED_RESELLER_SHOPPING", "P1", "P1 主搜购物卡乱价", True, False, False, est_bleed, f"主搜购物卡卖家 {payer_name or reg_domain or '未知渠道'} 未在授权零售白名单")
        return _out("OFFICIAL_CLEAN", "OK", "授权购物卡正常", False, False, True, 0.0, "授权购物卡主体校验通过，零点击跳过")
    if payer_ok and not fp["is_affiliate"]:
        return _out("OFFICIAL_CLEAN", "OK", "官方白名单排己", False, False, True, 0.0, f"实名付费方 {payer_name} 命中官方认证白名单且无联盟参数，零点击排己防烧自家广告费")
    if impersonates and payer_name and not payer_ok:
        return _out("P0_AD_HIJACKING_DIRECT", "P0", "P0 直跳劫持", True, True, False, est_bleed, f"展示域名/标题冒充官方，但 Google 实名付费方为非白名单主体 {payer_name} ({payer_country or '未知地区'})")
    if fp["is_affiliate"]:
        return _out("P0_AFFILIATE_TM_HIJACK", "P0", "P0 联盟品牌词劫持", True, True, False, est_bleed, f"静态链接直接检出 {fp['network']} 联盟指纹 ({fp['publisher_id'] or '待解包'})")
    if reg_domain in COMPETITOR_DOMAINS and "momcozy" not in headline.lower():
        return _out("P2_COMPETITOR_CONQUEST_LEGAL", "P2", "P2 竞品合规买词", False, False, False, 0.0, f"竞品 {COMPETITOR_DOMAINS[reg_domain]} 合规买词且未冒用商标，跳过二阶点击")
    return _out("P1_SUSPICIOUS_NEEDS_UNCLOAK", "P1", "P1 可疑待解包", False, True, False, est_bleed, "未命中官方白名单，需二阶住宅代理浏览器并行追踪取证")
