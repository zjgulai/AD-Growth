"""Momcozy brand-bidding verdicts, keyword tiers, whitelist logic and commission-loss priors."""
from __future__ import annotations

import csv
import io
import re
import urllib.parse
from datetime import datetime, timezone
from typing import Any

from ad_growth.redirect_uncloaker import (
    _domain_matches,
    _host,
    _scan_fingerprint_chain,
    extract_affiliate_fingerprint,
    is_amazon_retail_host,
    registrable_domain,
    static_unwrap_url,
    uncloak_redirect_chain,
)
from ad_growth.runtime_config import runtime_config

MOMCOZY_KEYWORD_TIERS: dict[str, list[str]] = {
    "TM_CORE": ["momcozy", "mom cozy", "momcozy official", "momcozy breast pump"],
    "TM_SKU": ["momcozy m5", "momcozy m9", "momcozy s12 pro", "momcozy air 1", "momcozy v1 pro", "momcozy v2", "momcozy nursing bra", "momcozy jelly strip"],
    "TM_PLUS_COUPON": ["momcozy coupon", "momcozy promo code", "momcozy discount code", "momcozy sale", "momcozy aeroflow", "momcozy insurance"],
}
OFFICIAL_WHITELIST_DOMAINS = {
    "SELF_OFFICIAL": ["momcozy.com"],
    "AUTHORIZED_PARTNER": ["aeroflowbreastpumps.com", "babylist.com", "target.com", "walmart.com", "boots.com"],
}
COMPETITOR_DOMAINS = {
    "eufy.com": "Eufy", "elvie.com": "Elvie", "willowpump.com": "Willow",
    "spectrababyusa.com": "Spectra", "medela.us": "Medela", "medela.com": "Medela", "babybuddha.com": "BabyBuddha",
}
COUPON_DOMAINS = {"slickdeals.net", "retailmenot.com", "couponbirds.com", "simplycodes.com", "wethrift.com", "joinhoney.com", "honey.com"}
MARKET_FACTORS = {"US": 1.0, "CA": 0.35, "GB": 0.50, "DE": 0.45, "FR": 0.40}
KEYWORD_PRIOR_CLICKS = {"TM_CORE": 1200.0, "TM_SKU": 450.0, "TM_PLUS_COUPON": 800.0}
MAX_CSV_ROWS = 5000


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def keyword_tier(keyword: str) -> str:
    text = " ".join((keyword or "").lower().split())
    coupon_modifiers = ("coupon", "promo code", "discount code", "sale", "aeroflow", "insurance")
    if any(term in text for term in MOMCOZY_KEYWORD_TIERS["TM_PLUS_COUPON"]) or ("momcozy" in text and any(modifier in text for modifier in coupon_modifiers)):
        return "TM_PLUS_COUPON"
    for tier in ("TM_SKU", "TM_CORE"):
        if any(term in text for term in MOMCOZY_KEYWORD_TIERS[tier]):
            return tier
    return "TM_CORE"


def _position_factor(position: Any) -> float:
    try:
        pos = int(position or 0)
    except (TypeError, ValueError):
        pos = 0
    return {1: 1.0, 2: 0.55, 3: 0.30}.get(pos, 0.15)


def _aov_for_keyword(keyword: str) -> float:
    skus = runtime_config.get_skus()
    text = (keyword or "").lower()
    sku_by_term = {"m9": "M9", "m5": "M5", "s12": "S12_PRO", "air 1": "AIR_1", "air_1": "AIR_1", "v2": "V2"}
    for term, code in sku_by_term.items():
        if term in text and code in skus:
            return float(skus[code]["aov_usd"])
    values = [float(skus[c]["aov_usd"]) for c in ("M9", "M5", "S12_PRO", "AIR_1", "V2") if c in skus]
    return sum(values) / max(1, len(values))


def estimate_commission_bleed(keyword: str, market: str, position: Any) -> dict[str, Any]:
    tier = keyword_tier(keyword)
    inputs = {
        "keyword_tier": tier, "keyword_tier_prior_clicks": KEYWORD_PRIOR_CLICKS[tier],
        "market_factor": MARKET_FACTORS.get((market or "US").upper(), 1.0),
        "position_factor": _position_factor(position), "assumed_cvr_pct": 3.5,
        "effective_aov_usd": round(_aov_for_keyword(keyword), 2), "assumed_commission_pct": 12.0,
    }
    amount = (inputs["keyword_tier_prior_clicks"] * inputs["market_factor"] * inputs["position_factor"]
              * inputs["assumed_cvr_pct"] / 100.0 * inputs["effective_aov_usd"] * inputs["assumed_commission_pct"] / 100.0)
    return {"est_monthly_commission_bleed_usd": round(amount, 2), "estimation_mode": "heuristic_prior_not_financial_actual", "estimation_inputs": inputs}


def _within_one_edit(value: str, target: str) -> bool:
    if abs(len(value) - len(target)) > 1:
        return False
    if len(value) == len(target):
        return sum(a != b for a, b in zip(value, target)) <= 1
    shorter, longer = (value, target) if len(value) < len(target) else (target, value)
    for index in range(len(longer)):
        if longer[:index] + longer[index + 1:] == shorter:
            return True
    return False


def _looks_like_momcozy(host: str) -> bool:
    labels = [re.sub(r"[^a-z0-9]", "", part.lower().replace("0", "o")) for part in (host or "").split(".")]
    labels = [x for x in labels if x]
    compact = "".join(labels)
    if "momcozy" in compact:
        return True
    candidates = set(labels)
    if len(labels) >= 2:
        candidates.add(labels[0] + labels[1])
    return any(_within_one_edit(candidate, "momcozy") for candidate in candidates)


def _amazon_official(url: str) -> bool:
    if not is_amazon_retail_host(url):
        return False
    path = urllib.parse.urlsplit(url).path.lower().rstrip("/") or "/"
    return bool(re.fullmatch(r"/(?:stores/)?momcozy(?:/.*)?", path))


def evaluate_brand_ad(row: dict[str, Any], uncloak_result: dict[str, Any] | None = None) -> dict[str, Any]:
    """Classify one normalized paid SERP row using affiliate-first verdict precedence."""
    ad_url = str(row.get("ad_url") or row.get("url") or row.get("link") or "")
    chain = [ad_url] + static_unwrap_url(ad_url)
    fp = (uncloak_result or {}).get("fingerprint") or _scan_fingerprint_chain(chain)
    final_url = str((uncloak_result or {}).get("final_url") or chain[-1] if chain else "")
    domain = registrable_domain(final_url or str(row.get("display_url") or ""))
    full_host = _host(final_url or str(row.get("display_url") or ""))
    copycat_surface = full_host or domain
    title_desc = (str(row.get("title") or "") + " " + str(row.get("description") or "")).lower()
    keyword = str(row.get("keyword") or "")
    competitor = COMPETITOR_DOMAINS.get(domain, "")
    whitelist_kind = ""
    for kind, domains in OFFICIAL_WHITELIST_DOMAINS.items():
        if any(_domain_matches(domain, d) or registrable_domain(domain) == d for d in domains):
            whitelist_kind = kind
            break
    if _amazon_official(final_url):
        whitelist_kind = "AMAZON_OFFICIAL_STORE"

    terminal_observed = bool((uncloak_result or {}).get("terminal_observed"))
    whitelist_evidence_verified = terminal_observed or final_url == ad_url
    if fp["is_affiliate"]:
        verdict = "P0_AFFILIATE_TM_HIJACK"
    elif not whitelist_kind and _looks_like_momcozy(copycat_surface):
        verdict = "P0_COPYCAT_PHISHING"
    elif competitor and "momcozy" in title_desc:
        verdict = "P0_COMPETITOR_TM_INFRINGEMENT"
    elif registrable_domain(domain) in COUPON_DOMAINS and keyword_tier(keyword) == "TM_PLUS_COUPON":
        verdict = "P1_COUPON_PARASITE_ARBITRAGE"
    elif competitor:
        verdict = "P2_COMPETITOR_CONQUEST_LEGAL"
    elif whitelist_kind:
        verdict = "PASS_OFFICIAL_OR_AUTHORIZED" if ad_url.strip() and whitelist_evidence_verified else "P1_UNATTRIBUTED_BRAND_INTERCEPT_REVIEW"
    else:
        verdict = "P1_UNATTRIBUTED_BRAND_INTERCEPT_REVIEW"

    incident = {
        **row, "final_url": final_url, "final_domain": domain, "competitor": competitor,
        "final_url_basis": str((uncloak_result or {}).get("final_url_basis") or "static_innermost_unverified"),
        "terminal_observed": terminal_observed,
        "fingerprint": fp, "verdict": verdict, "whitelist_kind": whitelist_kind,
        "evaluated_at": _now_iso(),
    }
    incident.update(estimate_commission_bleed(keyword, str(row.get("market") or "US"), row.get("position")))
    return incident


def _doc_field(value: Any, *, limit: int = 500) -> str:
    return " ".join(str(value or "").split())[:limit]


def build_enforcement_document(incident: dict[str, Any]) -> str:
    """Build a copy-ready operational draft while preserving human legal review."""
    verdict = str(incident.get("verdict") or "")
    fp = incident.get("fingerprint") or {}
    evidence = [
        f"Keyword / market / position: {_doc_field(incident.get('keyword'))} / {_doc_field(incident.get('market'))} / {_doc_field(incident.get('position'))}",
        f"Ad URL: {_doc_field(incident.get('ad_url'))}",
        f"Display URL: {_doc_field(incident.get('display_url'))}",
        f"Final or innermost URL: {_doc_field(incident.get('final_url'))}",
        f"URL evidence basis: {_doc_field(incident.get('final_url_basis')) or 'static_innermost_unverified'}",
        f"Evaluated at: {_doc_field(incident.get('evaluated_at'))}",
    ]
    review_note = "This is an operational enforcement draft generated from captured SERP evidence; legal counsel should review legal assertions before external filing."
    if verdict == "P0_AFFILIATE_TM_HIJACK":
        return "\n".join([
            "Subject: Commission clawback review — Momcozy brand-term affiliate traffic",
            f"Network: {_doc_field(fp.get('network')) or 'UNATTRIBUTED'}",
            f"Publisher ID: {_doc_field(fp.get('publisher_id')) or _doc_field(fp.get('associate_tag')) or 'UNKNOWN'}",
            "", "Evidence:", *[f"- {line}" for line in evidence], "",
            "Requested action:",
            "1. Place the attributed commission on hold pending network investigation.",
            "2. Investigate whether the publisher used Momcozy brand terms or misleading redirect chaining in violation of program terms.",
            "3. Confirm clawback, correction, or rejection of the attributed commission in writing.",
            "", review_note,
        ])
    if verdict == "P0_COMPETITOR_TM_INFRINGEMENT":
        return "\n".join([
            "Subject: Trademark use review — paid search advertisement references Momcozy",
            f"Destination domain: {_doc_field(incident.get('final_domain'))}",
            "", "Evidence:", *[f"- {line}" for line in evidence],
            f"- Ad title: {_doc_field(incident.get('title'))}", f"- Ad description: {_doc_field(incident.get('description'))}", "",
            "Requested action:",
            "1. Preserve SERP screenshot, timestamp, keyword, market, ad copy, and final landing URL.",
            "2. Review whether the advertisement creates confusingly improper use of the Momcozy trademark.",
            "3. Submit a platform trademark complaint or counsel-reviewed notice if the use is not nominative, licensed, or otherwise permitted.",
            "", review_note,
        ])
    if verdict == "P0_COPYCAT_PHISHING":
        return "\n".join([
            "Subject: Copycat or phishing domain review — Momcozy lookalike destination",
            f"Suspicious domain: {_doc_field(incident.get('final_domain'))}",
            "", "Evidence:", *[f"- {line}" for line in evidence], "",
            "Requested action:",
            "1. Preserve the redirect chain, DNS/registrar evidence, screenshot, and capture timestamp before the destination changes.",
            "2. Review the destination for consumer confusion, credential collection, counterfeit sales, or malware risk.",
            "3. Submit registrar, hosting, payment-provider, search-platform, or counsel-reviewed abuse notices as appropriate.",
            "", review_note,
        ])
    return ""


def parse_brand_serp_csv(csv_text: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse uploaded SERP CSV; required columns are enforced by the transport boundary."""
    warnings: list[str] = []
    reader = csv.DictReader(io.StringIO(csv_text or ""))
    rows: list[dict[str, Any]] = []
    for index, row in enumerate(reader, start=1):
        if index > MAX_CSV_ROWS:
            warnings.append(f"row_limit_truncated_at_{MAX_CSV_ROWS}")
            break
        rows.append({str(k or "").strip(): str(v or "").strip() for k, v in row.items() if k is not None})
    return rows, warnings
