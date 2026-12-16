"""Shared scan/sample/scan-result assembly for Brand Guard and Competitor Aff surfaces."""
from __future__ import annotations

import csv, hashlib, json, math, os, re, urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ad_growth import data_hub_store as hub
from ad_growth.brand_aff_store import AFF_TABLE, BRAND_TABLE, load_snapshot, save_snapshot
from ad_growth.brand_bidding_guard import MAX_CSV_ROWS, MOMCOZY_KEYWORD_TIERS, build_enforcement_document, evaluate_brand_ad, parse_brand_serp_csv, uncloak_redirect_chain
from ad_growth.competitor_affiliate_intel import COMPETITORS, analyze_competitor_touchpoints, parse_competitor_aff_csv
from ad_growth.config import settings
from ad_growth.credential_vault import resolve_secret
from ad_growth.data_router import execute_routed_collection

MAX_INLINE_CSV_BYTES = 10 * 1024 * 1024
BRAND_REQUIRED_COLUMNS = {"keyword", "market", "position", "ad_url", "display_url", "title", "description"}
AFF_REQUIRED_COLUMNS = {"competitor", "market", "publisher_name", "publisher_domain_or_channel", "outbound_aff_url"}
BRAND_MARKETS = {"US", "CA", "GB", "DE", "FR"}
PROVIDER_COSTS = {"litescrape": 0.00015, "dataforseo": 0.0024, "auto": 0.00015, "monid": 0.00015}
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
BRAND_SAMPLE_CSV = DATA_DIR / "sample_momcozy_brand_serp_ads.csv"
AFF_SAMPLE_CSV = DATA_DIR / "sample_competitor_aff_footprints.csv"

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_safe_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return json.loads(json.dumps(rows, ensure_ascii=False, allow_nan=False))


def _validated_max_cost(value: Any) -> float:
    if isinstance(value, bool):
        raise ValueError("max_cost_usd must be a finite number >= 0")
    try:
        cap = float(value or 0.0)
    except (TypeError, ValueError) as exc:
        raise ValueError("max_cost_usd must be a finite number >= 0") from exc
    if not math.isfinite(cap) or cap < 0.0:
        raise ValueError("max_cost_usd must be a finite number >= 0")
    return cap


def empty_paid_coverage() -> dict[str, Any]:
    return {"requested_serp_items": 0, "returned_serp_items": 0, "paid_items": 0, "coverage_ratio": 0.0, "is_complete_paid_serp_coverage": False}


def _load_sample_rows(path: Path) -> list[dict[str, Any]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def sample_brand_serp_rows() -> list[dict[str, Any]]:
    return _load_sample_rows(BRAND_SAMPLE_CSV)


def sample_competitor_aff_rows() -> list[dict[str, Any]]:
    return _load_sample_rows(AFF_SAMPLE_CSV)

def _validate_csv_text(csv_text: str, required: set[str], label: str) -> tuple[list[dict[str, Any]], list[str]]:
    csv_text = (csv_text or "").removeprefix("\ufeff")
    if len(csv_text.encode("utf-8")) > MAX_INLINE_CSV_BYTES:
        raise ValueError(f"{label} csv_text exceeds 10MB inline MCP/HTTP bridge cap")
    rows, warnings = parse_brand_serp_csv(csv_text) if label == "Brand Guard" else parse_competitor_aff_csv(csv_text)
    if any("row_limit_truncated" in item for item in warnings):
        raise ValueError(f"{label} CSV exceeds row_limit={MAX_CSV_ROWS}; split the file instead of truncating evidence")
    if label == "Brand Guard":
        paid_rows = [row for row in rows if str(row.get("serp_item_type") or "").strip().lower() in {"", "paid"}]
        excluded = len(rows) - len(paid_rows)
        if excluded:
            warnings.append(f"non_paid_rows_excluded={excluded}")
        rows = paid_rows
    if not rows:
        raise ValueError(f"{label} CSV contains no data rows with serp_item_type=paid" if label == "Brand Guard" else f"{label} CSV contains no data rows")
    missing = sorted(required - set(rows[0]))
    if missing:
        raise ValueError(f"{label} CSV missing required columns: {', '.join(missing)}")
    return rows, warnings


def _brand_result(rows: list[dict[str, Any]], *, mode: str, market: str, source_filename: str, scan_errors: list[dict[str, Any]], cost_receipt: dict[str, Any], waterfall_trace: list[dict[str, Any]], coverage: dict[str, Any], has_successful_coverage: bool = False) -> dict[str, Any]:
    incidents = [evaluate_brand_ad(row, row.get("uncloak_result")) for row in rows]
    for idx, incident in enumerate(incidents, start=1):
        digest = hashlib.sha256(("|".join(str(incident.get(key) or "") for key in ("ad_url", "keyword", "market", "position")) or str(idx)).encode("utf-8")).hexdigest()[:12]
        incident["evidence_id"] = f"BG-{digest}"
        incident["enforcement_document"] = build_enforcement_document(incident)
    kpis = {
        "p0_affiliate_hijack_count": sum(1 for x in incidents if x["verdict"] == "P0_AFFILIATE_TM_HIJACK"),
        "est_monthly_commission_bleed_usd": round(sum(float(x.get("est_monthly_commission_bleed_usd") or 0.0) for x in incidents if x["verdict"] == "P0_AFFILIATE_TM_HIJACK"), 2),
        "p0_tm_or_phishing_count": sum(1 for x in incidents if x["verdict"] in {"P0_COMPETITOR_TM_INFRINGEMENT", "P0_COPYCAT_PHISHING"}),
        "p2_legal_conquest_count": sum(1 for x in incidents if x["verdict"] == "P2_COMPETITOR_CONQUEST_LEGAL"),
    }
    informational_statuses = {"PAID_SERP_SKIPPED_MAX_COST_ZERO", "LIVE_PROVIDER_UNAVAILABLE_NO_PAID_SERP_KEY"}
    hard_scan_errors = [e for e in scan_errors if str(e.get("status") or "") not in informational_statuses]
    return {
        "status": "PARTIAL_SUCCESS" if hard_scan_errors and (incidents or has_successful_coverage) else "FAILED" if hard_scan_errors else "OK",
        "data_source_mode": mode, "source_filename": source_filename, "market": market,
        "incidents": _json_safe_rows(incidents), "kpis": kpis, "scan_errors": scan_errors,
        "paid_coverage": coverage, "cost_receipt": cost_receipt, "waterfall_trace": waterfall_trace,
        "cache_hit": False, "normalization_warnings": [], "generated_at": _now(),
    }


def brand_guard_summary(store: Any) -> dict[str, Any]:
    snapshot = load_snapshot(store, BRAND_TABLE)
    if snapshot:
        for key in ("status", "data_source_mode", "source_filename", "market", "generated_at"):
            snapshot.setdefault(key, "")
        for key in ("incidents", "scan_errors", "waterfall_trace", "normalization_warnings"):
            snapshot.setdefault(key, [])
        for key in ("kpis", "paid_coverage", "cost_receipt"):
            snapshot.setdefault(key, {})
        snapshot.setdefault("cache_hit", False)
        return snapshot
    return _brand_result(sample_brand_serp_rows(), mode="sample_builtin", market="US", source_filename="builtin_brand_guard_sample", scan_errors=[], cost_receipt={"estimated_cost_usd": 0.0, "actual_cost_usd": 0.0, "calls": 0}, waterfall_trace=[], coverage=empty_paid_coverage())


def brand_guard_trigger_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert the public Brand Guard summary into Trigger Hub add() kwargs without exposing store internals."""
    if str(payload.get("data_source_mode") or "") not in {"uploaded_csv", "live_provider"}:
        return []
    rows: list[dict[str, Any]] = []
    for row in payload.get("incidents", []):
        verdict = str(row.get("verdict") or "")
        fp = row.get("fingerprint") or {}
        keyword = str(row.get("keyword") or "")
        evidence = f"keyword={keyword}; network={fp.get('network','')}; publisher={fp.get('publisher_id','')}; final_domain={row.get('final_domain','')}"
        if verdict == "P0_AFFILIATE_TM_HIJACK":
            tier = "TIER2_SAFETY_TRACKING_DEFENSE"
            root = f"RC_BRAND_AFF_HIJACK:{fp.get('network','UNKNOWN')}:{fp.get('publisher_id','UNKNOWN')}"
            title = f"品牌词联盟劫持：{keyword}"
            action = "导出执法证据并向联盟网络发起 clawback/拒付"
        elif verdict in {"P0_COPYCAT_PHISHING", "P0_COMPETITOR_TM_INFRINGEMENT"}:
            tier = "TIER1_COMPLIANCE"
            root = f"RC_BRAND_TM_OR_COPYCAT:{verdict}:{row.get('final_domain','')}"
            title = f"品牌词商标/仿冒风险：{keyword}"
            action = "导出取证 CSV，提交商标投诉或仿冒域名投诉"
        else:
            continue
        rows.append({"engine": "brand_guard", "tier": tier, "root_cause": root, "title": title, "severity": "P0", "sku_code": "", "channel": "offsite_serp", "action": action, "evidence": evidence, "details": {"evidence_id": row.get("evidence_id", ""), "verdict": verdict}})
    return rows


def _provider_key_available(provider: str, store: Any = None) -> bool:
    if provider == "litescrape":
        return bool(resolve_secret(store, "LITESCRAPE_API_KEY"))
    if provider == "dataforseo":
        return bool(resolve_secret(store, "DATAFORSEO_API_KEY"))
    if provider == "monid":
        return bool(resolve_secret(store, "MONID_API_KEY"))
    return bool(resolve_secret(store, "LITESCRAPE_API_KEY") or resolve_secret(store, "DATAFORSEO_API_KEY"))


def _provider_available(provider: str, store: Any = None) -> bool:
    try:
        return _provider_key_available(provider, store)
    except TypeError:
        return _provider_key_available(provider)


def _monid_paid_wallet_ready(store: Any) -> bool:
    """v4.9: Monid 0-Markup paid SERP is only eligible when wallet policy and budget allow."""
    try:
        from ad_growth.data_router_budget import paid_wallet_allowed
        return bool(resolve_secret(store, "MONID_API_KEY")) and paid_wallet_allowed(store)
    except Exception:
        return False


def _monid_serp_configured() -> bool:
    provider = os.getenv("MONID_SERP_PROVIDER", "").strip() or str(getattr(settings, "monid_serp_provider", "") or "").strip()
    endpoint = os.getenv("MONID_SERP_ENDPOINT", "").strip() or str(getattr(settings, "monid_serp_endpoint", "") or "").strip()
    return bool(provider and endpoint)


def _select_paid_serp_provider(provider: str, store: Any = None, total_cap: float = 0.0) -> str:
    """Prefer configured direct paid SERP keys, then budget-allowed Monid; never fall through to organic SERP rows."""
    if provider in {"litescrape", "dataforseo"}:
        return provider if _provider_available(provider, store) else ""
    if provider == "monid":
        return "monid" if store is not None and _monid_paid_wallet_ready(store) and total_cap > 0.0 and _monid_serp_configured() else ""
    if _provider_available("litescrape", store):
        return "litescrape"
    if _provider_available("dataforseo", store):
        return "dataforseo"
    if store is not None and _monid_paid_wallet_ready(store) and total_cap > 0.0 and _monid_serp_configured():
        return "monid"
    return ""


async def scan_brand_guard(store: Any, *, market: str = "US", keywords: str = "", max_cost_usd: float = 0.0, provider: str = "auto", allow_network: bool = False, csv_text: str = "", source_filename: str = "", persist: bool = True) -> dict[str, Any]:
    market = (market or "US").upper()
    if market not in BRAND_MARKETS:
        raise ValueError("Brand Guard market must be exactly one of US, CA, GB, DE, FR")
    provider = (provider or "auto").lower()
    if provider not in {"auto", "litescrape", "dataforseo", "monid", "replay"}:
        raise ValueError("provider must be auto, litescrape, dataforseo, monid or replay")
    coverage = empty_paid_coverage()
    scan_errors: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []
    cost_receipt = {"estimated_cost_usd": 0.0, "actual_cost_usd": 0.0, "calls": 0}
    csv_warnings: list[str] = []
    processing_warnings: list[str] = []
    if csv_text.strip():
        rows, csv_warnings = _validate_csv_text(csv_text, BRAND_REQUIRED_COLUMNS, "Brand Guard")
        result = _brand_result(rows, mode="uploaded_csv", market=market, source_filename=source_filename or "inline_mcp_payload.csv", scan_errors=[], cost_receipt=cost_receipt, waterfall_trace=[], coverage=coverage)
    else:
        terms = [x.strip() for x in keywords.replace("\n", ",").split(",") if x.strip()]
        if not terms:
            terms = [term for tier in MOMCOZY_KEYWORD_TIERS.values() for term in tier]
        if len(terms) > 30:
            raise ValueError("Brand Guard keywords safety cap is 30 per scan")
        total_cap = _validated_max_cost(max_cost_usd)
        selected_provider = _select_paid_serp_provider(provider, store=store, total_cap=total_cap)
        if provider == "monid" and not selected_provider:
            policy = hub.get_policy(store) if store is not None else {}
            if policy.get("max_cost_zero_lock"):
                blocked_status, error_status, reason = "BLOCKED_MAX_COST_ZERO_LOCK", "PAID_SERP_SKIPPED_MAX_COST_ZERO", "maxCost=$0 硬锁已开启，Monid 付费 SERP 被拦截"
            elif not policy.get("allow_monid_paid_wallet"):
                blocked_status, error_status, reason = "BLOCKED_MONID_PAID_WALLET_DISABLED", "BLOCKED_MONID_PAID_WALLET_DISABLED", "Monid 充值钱包开关未开启；请在数据源策略中开启"
            elif not _provider_available("monid", store):
                blocked_status, error_status, reason = "FAILED", "LIVE_PROVIDER_UNAVAILABLE_NO_PAID_SERP_KEY", "MONID_API_KEY 未配置"
            elif not _monid_serp_configured():
                blocked_status, error_status, reason = "BLOCKED_MONID_SERP_UNCONFIGURED", "BLOCKED_MONID_SERP_UNCONFIGURED", "请设置 MONID_SERP_PROVIDER 与 MONID_SERP_ENDPOINT 并通过 /v1/inspect 核验"
            else:
                blocked_status, error_status, reason = "BLOCKED_MAX_COST_CAP", "PAID_SERP_SKIPPED_MAX_COST_ZERO", "max_cost_usd 必须大于 0 才能调用 Monid 付费 SERP"
            scan_errors.append({"status": error_status, "blocker": reason})
            result = _brand_result([], mode="blocked_before_provider_call", market=market, source_filename=source_filename, scan_errors=scan_errors, cost_receipt=cost_receipt, waterfall_trace=[], coverage=coverage)
            result["status"] = blocked_status
            result["provider_mode"] = "live_monid_paid_serp"
        elif provider == "replay" or total_cap <= 0.0 or not selected_provider:
            if provider != "replay" and total_cap <= 0.0:
                scan_errors.append({"status": "PAID_SERP_SKIPPED_MAX_COST_ZERO", "blocker": "maxCost=0 hard lock: paid SERP collection skipped; deterministic replay evidence only"})
            elif provider != "replay" and not selected_provider:
                scan_errors.append({"status": "LIVE_PROVIDER_UNAVAILABLE_NO_PAID_SERP_KEY", "blocker": "requested paid SERP provider key is not configured; deterministic replay evidence only"})
            result = _brand_result(sample_brand_serp_rows(), mode="deterministic_replay", market=market, source_filename=source_filename, scan_errors=scan_errors, cost_receipt=cost_receipt, waterfall_trace=[], coverage=coverage)
            if provider == "auto" and total_cap > 0.0 and _provider_available("monid", store) and _monid_paid_wallet_ready(store) and not _monid_serp_configured():
                scan_errors[:] = [{"status": "BLOCKED_MONID_SERP_UNCONFIGURED", "blocker": "请设置 MONID_SERP_PROVIDER 与 MONID_SERP_ENDPOINT 并通过 /v1/inspect 核验"}]
                result = _brand_result([], mode="blocked_before_provider_call", market=market, source_filename=source_filename, scan_errors=scan_errors, cost_receipt=cost_receipt, waterfall_trace=[], coverage=coverage)
                result["status"] = "BLOCKED_MONID_SERP_UNCONFIGURED"
        else:
            estimated = round(len(terms) * PROVIDER_COSTS[selected_provider], 6)
            cost_receipt["estimated_cost_usd"] = estimated
            if estimated > total_cap:
                result = _brand_result([], mode="blocked_before_provider_call", market=market, source_filename=source_filename, scan_errors=[{"status": "BLOCKED_MAX_COST_CAP", "estimated_cost_usd": estimated, "max_cost_usd": max_cost_usd}], cost_receipt=cost_receipt, waterfall_trace=[], coverage=coverage)
                result["status"] = "BLOCKED_MAX_COST_CAP"
            else:
                collected: list[dict[str, Any]] = []
                cache_hit_seen = False
                live_completed = False
                successful_paid_responses = 0
                connector = {"litescrape": "litescrape_serp", "dataforseo": "dataforseo_serp", "monid": "monid_paid_google_serp"}[selected_provider]
                for term in terms:
                    remaining_cap = round(max(0.0, total_cap - float(cost_receipt["actual_cost_usd"])), 6)
                    if remaining_cap <= 0.0:
                        scan_errors.append({"keyword": term, "status": "BLOCKED_MAX_COST_CAP", "blocker": "cumulative scan budget exhausted"})
                        break
                    outcome = await execute_routed_collection(store, "serp_seo_geo", term, market, max_cost_usd=remaining_cap, connector_id=connector, force_refresh=(selected_provider != "monid"), serp_result_type="paid")
                    cache_hit_seen = cache_hit_seen or bool(outcome.get("cache_hit"))
                    trace.extend(outcome.get("waterfall_trace") or [])
                    cost_receipt["actual_cost_usd"] = round(cost_receipt["actual_cost_usd"] + float(outcome.get("charged_data_api_cost_usd") or 0.0), 6)
                    cost_receipt["calls"] += int((outcome.get("cost_receipt") or {}).get("calls") or 0)
                    if outcome.get("status") != "COMPLETED":
                        scan_errors.append({"keyword": term, "status": outcome.get("status"), "blocker": outcome.get("blocker", "")})
                        continue
                    if outcome.get("provider_mode") == "deterministic_replay":
                        scan_errors.append({"keyword": term, "status": "LIVE_PROVIDER_UNAVAILABLE_REPLAY_ONLY", "blocker": "paid SERP waterfall reached deterministic replay; synthetic rows are excluded"})
                        continue
                    if outcome.get("provider_mode") == "cache":
                        scan_errors.append({"keyword": term, "status": "CACHE_HIT_ROWS_UNAVAILABLE", "blocker": "cache hit stores markdown only and cannot be used as paid-placement enforcement evidence"})
                        continue
                    live_completed = True
                    if any(row.get("serp_item_type") == "paid" for row in outcome.get("rows") or []) or outcome.get("provider_paid_coverage") is True:
                        successful_paid_responses += 1
                    non_paid_rows = 0
                    for row in outcome.get("rows") or []:
                        if row.get("serp_item_type") != "paid":
                            non_paid_rows += 1
                            continue
                        row = dict(row)
                        row.setdefault("keyword", term)
                        row.setdefault("market", market)
                        collected.append(row)
                    if non_paid_rows:
                        scan_errors.append({"keyword": term, "status": "NON_PAID_ROWS_EXCLUDED", "blocker": f"{non_paid_rows} rows lacked serp_item_type=paid and were excluded from enforcement evidence"})
                coverage.update({"requested_serp_items": len(terms), "returned_serp_items": len(collected), "paid_items": sum(1 for row in collected if row.get("serp_item_type") == "paid"), "successful_provider_queries": successful_paid_responses})
                coverage["coverage_ratio"] = round(successful_paid_responses / len(terms), 4) if terms else 0.0
                coverage["is_complete_paid_serp_coverage"] = successful_paid_responses == len(terms)
                if allow_network and len(collected) > 20:
                    processing_warnings.append(f"network_uncloak_truncated=20_of_{len(collected)}; remaining rows use static evidence only")
                if allow_network:
                    for row in collected[:20]:
                        try:
                            row["uncloak_result"] = await uncloak_redirect_chain(str(row.get("ad_url") or ""), allow_network=True)
                        except ValueError as exc:
                            scan_errors.append({"keyword": row.get("keyword", ""), "status": "UNCLOAK_INPUT_ERROR", "blocker": str(exc)})
                        except Exception as exc:
                            scan_errors.append({"keyword": row.get("keyword", ""), "status": "UNCLOAK_RUNTIME_ERROR", "blocker": type(exc).__name__})
                result = _brand_result(collected, mode="live_provider" if live_completed else "deterministic_replay", market=market, source_filename=source_filename, scan_errors=scan_errors, cost_receipt=cost_receipt, waterfall_trace=trace, coverage=coverage, has_successful_coverage=successful_paid_responses > 0)
                result["cache_hit"] = cache_hit_seen
                result["provider_mode"] = "live_monid_paid_serp" if selected_provider == "monid" else f"{selected_provider}_paid_direct"
                result["source_evidence"] = {"provider": selected_provider, "connector": connector, "market": market}
    result["normalization_warnings"] = csv_warnings + processing_warnings
    if persist and result["status"] != "FAILED" and not str(result["status"]).startswith("BLOCKED"):
        save_snapshot(store, BRAND_TABLE, result, source_filename)
    return result

def competitor_aff_summary(store: Any) -> dict[str, Any]:
    snapshot = load_snapshot(store, AFF_TABLE)
    if snapshot:
        for key in ("status", "data_source_mode", "source_filename", "market", "generated_at"):
            snapshot.setdefault(key, "")
        for key in ("touchpoints", "signals", "watchlist", "scan_errors", "waterfall_trace", "normalization_warnings"):
            snapshot.setdefault(key, [])
        for key in ("competitors", "cost_receipt"):
            snapshot.setdefault(key, {})
        snapshot.setdefault("cache_hit", False)
        return snapshot
    return analyze_competitor_touchpoints(sample_competitor_aff_rows(), market="NA", data_source_mode="sample_builtin", source_filename="builtin_competitor_aff_sample")


def _competitor_queries() -> list[tuple[str, str]]:
    return [(comp, q.format(competitor=comp)) for comp in COMPETITORS for q in ("{competitor} breast pump review", "{competitor} breast pump discount code", "best wearable breast pump {competitor}")]


def _aff_fanout_markets(market: str) -> list[str]:
    market = (market or "NA").upper()
    if market == "NA":
        return ["US", "CA"]
    if market == "EU":
        return ["DE", "GB", "FR"]
    raise ValueError("market must be NA or EU")


def _serp_rows_to_touchpoints(competitor: str, market: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output = []
    for row in rows:
        url = str(row.get("url") or row.get("ad_url") or row.get("link") or "")
        domain = str(row.get("advertiser_domain") or row.get("display_url") or url)
        output.append({"competitor": competitor, "market": market, "publisher_name": str(row.get("title") or domain), "publisher_domain_or_channel": domain, "outbound_aff_url": url, "monthly_traffic_or_views": 0, "rank_position_in_article": row.get("position") or 0, "momcozy_present": ""})
    return output


def _first_outbound_url(item: dict[str, Any]) -> str:
    for key in ("outbound_aff_url", "affiliate_url", "outbound_url", "outbound_link"):
        value = str(item.get(key) or "").strip()
        if value.startswith(("http://", "https://")):
            return value
    text = " ".join(str(item.get(key) or "") for key in ("body", "text", "content", "description"))
    urls = [u.rstrip(".,;!?)\"]'") for u in re.findall(r"https?://[^\s<>\"')\]]+", text)]
    external = []
    for value in urls:
        host = (urllib.parse.urlsplit(value).hostname or "").lower()
        if not any(host == d or host.endswith("." + d) for d in ("youtube.com", "youtu.be", "reddit.com")):
            external.append(value)
    if external:
        return external[0]
    direct = str(item.get("url") or "").strip()
    if direct.startswith(("http://", "https://")):
        host = (urllib.parse.urlsplit(direct).hostname or "").lower()
        if not any(host == d or host.endswith("." + d) for d in ("youtube.com", "youtu.be", "reddit.com")):
            return direct
    return ""


def _extract_view_count(item: dict[str, Any]) -> float:
    candidates = [item.get(key) for key in ("monthly_traffic_or_views", "view_count", "views", "viewCount", "video_view_count", "play_count")]
    stats = item.get("statistics") if isinstance(item.get("statistics"), dict) else {}
    candidates.extend(stats.get(key) for key in ("viewCount", "view_count", "views"))
    for value in candidates:
        try:
            number = float(str(value or "").replace(",", ""))
            if math.isfinite(number) and number >= 0.0:
                return number
        except (TypeError, ValueError):
            continue
    return 0.0


def _social_item_to_touchpoint(competitor: str, market: str, item: dict[str, Any]) -> dict[str, Any]:
    source = str(item.get("source") or "youtube")
    return {"competitor": competitor, "market": market, "publisher_name": str(item.get("title") or source), "publisher_domain_or_channel": "youtube.com" if source == "youtube" else "reddit.com", "outbound_aff_url": _first_outbound_url(item), "content_url": str(item.get("content_url") or item.get("url") or ""), "monthly_traffic_or_views": _extract_view_count(item), "rank_position_in_article": 0, "momcozy_present": ""}


async def scan_competitor_aff(store: Any, *, market: str = "NA", max_cost_usd: float = 0.0, csv_text: str = "", refresh: bool = False, include_monid_zero_cost: bool = True, include_serp: bool = True, source_filename: str = "", persist: bool = True) -> dict[str, Any]:
    market = (market or "NA").upper()
    markets = _aff_fanout_markets(market)
    scan_errors: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []
    cost_receipt = {"estimated_cost_usd": 0.0, "actual_cost_usd": 0.0, "calls": 0}
    cache_hit_seen = False
    csv_warnings: list[str] = []
    if csv_text.strip():
        rows, csv_warnings = _validate_csv_text(csv_text, AFF_REQUIRED_COLUMNS, "Competitor Aff")
        result = analyze_competitor_touchpoints(rows, market=market, data_source_mode="uploaded_csv", source_filename=source_filename or "inline_mcp_payload.csv")
    else:
        total_cap = _validated_max_cost(max_cost_usd)
        has_live_keys = bool(resolve_secret(store, "EXA_API_KEY") or resolve_secret(store, "TIKHUB_API_KEY"))
        live_sweep = None
        if total_cap > 0.0 and has_live_keys and store is not None:
            from ad_growth.live_autopilot_service import execute_competitor_aff_live_sweep
            live_sweep = await execute_competitor_aff_live_sweep(store, list(COMPETITORS), market, max_cost_usd=total_cap)
            cost_receipt["estimated_cost_usd"] = round(float(live_sweep.get("estimated_cost_usd") or cost_receipt["estimated_cost_usd"] or 0.0), 6)
            cost_receipt["actual_cost_usd"] = round(float(live_sweep.get("cost_usd") or 0.0), 6)
            cost_receipt["calls"] = int(live_sweep.get("calls") or 0)
            trace.append({"step": 1, "event": "competitor_aff_live_sweep", "sources": live_sweep.get("sources_used") or [], "cache_hit": bool(live_sweep.get("cache_hit"))})
            scan_errors.extend(live_sweep.get("errors") or [])
            cache_hit_seen = bool(live_sweep.get("cache_hit"))
        if live_sweep is not None and live_sweep.get("status") != "COMPLETED":
            blocked = str(live_sweep.get("status") or "FAILED")
            result = analyze_competitor_touchpoints([], market=market, data_source_mode="blocked_before_provider_call", source_filename=source_filename)
            result["status"] = blocked
            if blocked.startswith("BLOCKED_") and not scan_errors:
                scan_errors.append({"status": blocked, "blocker": "实时双引擎被策略或预算闸门阻断，未调用 Provider"})
        elif live_sweep is not None and live_sweep.get("touchpoints"):
            result = analyze_competitor_touchpoints(live_sweep["touchpoints"], market=market, data_source_mode="live_provider", source_filename=source_filename)
            result["provider_mode"] = "live_provider"
            result["source_evidence"] = {"sources": live_sweep.get("sources_used") or [], "cache_hit": bool(live_sweep.get("cache_hit"))}
            coverage_errors = [e for e in scan_errors if e.get("status") != "LIVE_PROVIDER_UNAVAILABLE_NO_PAID_SERP_KEY"]
            if coverage_errors:
                result["status"] = "PARTIAL_SUCCESS"
        elif total_cap <= 0.0 and not refresh:
            result = analyze_competitor_touchpoints(sample_competitor_aff_rows(), market=market, data_source_mode="deterministic_replay", source_filename=source_filename)
        else:
            rows: list[dict[str, Any]] = []
            live_provider_seen = False
            queries = _competitor_queries()
            serp_requested = bool(include_serp and total_cap > 0.0)
            selected_serp_provider = _select_paid_serp_provider("auto", store=store, total_cap=total_cap) if serp_requested else ""
            estimated = round(len(queries) * len(markets) * PROVIDER_COSTS[selected_serp_provider], 6) if serp_requested and selected_serp_provider else 0.0
            cost_receipt["estimated_cost_usd"] = estimated
            if include_serp and total_cap <= 0.0:
                scan_errors.append({"status": "PAID_SERP_SKIPPED_MAX_COST_ZERO", "blocker": "maxCost=0 hard lock: paid SERP collection skipped; zero-cost/free and replay evidence only"})
            if serp_requested and not selected_serp_provider:
                scan_errors.append({"status": "LIVE_PROVIDER_UNAVAILABLE_NO_PAID_SERP_KEY", "blocker": "neither LITESCRAPE_API_KEY nor DATAFORSEO_API_KEY is configured; paid SERP collection skipped"})
            if serp_requested and selected_serp_provider and estimated > total_cap:
                result = analyze_competitor_touchpoints([], market=market, data_source_mode="blocked_before_provider_call", source_filename=source_filename)
                result["status"] = "BLOCKED_MAX_COST_CAP"
                result["scan_errors"] = [{"status": "BLOCKED_MAX_COST_CAP", "estimated_cost_usd": estimated, "max_cost_usd": max_cost_usd}]
            else:
                if include_monid_zero_cost:
                    for comp, query in [item for item in queries if not item[1].startswith("best wearable")][:12]:
                        outcome = await execute_routed_collection(store, "social_video_voc", query, markets[0], max_cost_usd=0.0, force_refresh=False)
                        cache_hit_seen = cache_hit_seen or bool(outcome.get("cache_hit"))
                        trace.extend(outcome.get("waterfall_trace") or [])
                        cost_receipt["actual_cost_usd"] = round(cost_receipt["actual_cost_usd"] + float(outcome.get("charged_data_api_cost_usd") or 0.0), 6)
                        cost_receipt["calls"] += int((outcome.get("cost_receipt") or {}).get("calls") or 0)
                        if outcome.get("status") != "COMPLETED":
                            scan_errors.append({"competitor": comp, "query": query, "market": markets[0], "status": outcome.get("status"), "blocker": outcome.get("blocker", "")})
                            continue
                        if outcome.get("provider_mode") == "deterministic_replay":
                            continue
                        if outcome.get("provider_mode") == "cache":
                            scan_errors.append({"competitor": comp, "query": query, "market": markets[0], "status": "CACHE_HIT_ROWS_UNAVAILABLE", "blocker": "cache hit stores markdown only and cannot be used as row-level affiliate evidence"})
                            continue
                        live_provider_seen = True
                        for item in outcome.get("rows") or []:
                            rows.append(_social_item_to_touchpoint(comp, markets[0], item))
                if serp_requested and selected_serp_provider:
                    serp_connector = {"litescrape": "litescrape_serp", "dataforseo": "dataforseo_serp", "monid": "monid_paid_google_serp"}[selected_serp_provider]
                    for scan_market in markets:
                        for comp, query in queries:
                            remaining_cap = round(max(0.0, total_cap - float(cost_receipt["actual_cost_usd"])), 6)
                            if remaining_cap <= 0.0:
                                scan_errors.append({"competitor": comp, "query": query, "market": scan_market, "status": "BLOCKED_MAX_COST_CAP", "blocker": "cumulative scan budget exhausted"})
                                break
                            outcome = await execute_routed_collection(store, "serp_seo_geo", query, scan_market, max_cost_usd=remaining_cap, connector_id=serp_connector, force_refresh=True, serp_result_type="mixed")
                            cache_hit_seen = cache_hit_seen or bool(outcome.get("cache_hit"))
                            trace.extend(outcome.get("waterfall_trace") or [])
                            cost_receipt["actual_cost_usd"] = round(cost_receipt["actual_cost_usd"] + float(outcome.get("charged_data_api_cost_usd") or 0.0), 6)
                            cost_receipt["calls"] += int((outcome.get("cost_receipt") or {}).get("calls") or 0)
                            if outcome.get("status") != "COMPLETED":
                                scan_errors.append({"competitor": comp, "query": query, "market": scan_market, "status": outcome.get("status"), "blocker": outcome.get("blocker", "")})
                                continue
                            if outcome.get("provider_mode") == "deterministic_replay":
                                scan_errors.append({"competitor": comp, "query": query, "market": scan_market, "status": "LIVE_PROVIDER_UNAVAILABLE_REPLAY_ONLY", "blocker": "SERP waterfall reached deterministic replay; synthetic rows are excluded"})
                                continue
                            if outcome.get("provider_mode") == "cache":
                                scan_errors.append({"competitor": comp, "query": query, "market": scan_market, "status": "CACHE_HIT_ROWS_UNAVAILABLE", "blocker": "cache hit stores markdown only and cannot be used as row-level affiliate evidence"})
                                continue
                            live_provider_seen = True
                            rows.extend(_serp_rows_to_touchpoints(comp, scan_market, outcome.get("rows") or []))
                if rows or live_provider_seen:
                    result = analyze_competitor_touchpoints(rows, market=market, data_source_mode="live_provider", source_filename=source_filename)
                else:
                    result = analyze_competitor_touchpoints(sample_competitor_aff_rows(), market=market, data_source_mode="deterministic_replay", source_filename=source_filename)
                coverage_gap_errors = [e for e in scan_errors if e.get("status") != "PAID_SERP_SKIPPED_MAX_COST_ZERO"]
                hard_errors = [e for e in coverage_gap_errors if str(e.get("status") or "") != "LIVE_PROVIDER_UNAVAILABLE_NO_PAID_SERP_KEY"]
                if (rows or live_provider_seen) and coverage_gap_errors:
                    result["status"] = "PARTIAL_SUCCESS"
                elif not rows and not live_provider_seen and hard_errors:
                    result["status"] = "FAILED"
    result["normalization_warnings"] = csv_warnings
    result["scan_errors"] = scan_errors or result.get("scan_errors", [])
    result["cost_receipt"] = cost_receipt
    result["waterfall_trace"] = trace
    result["cache_hit"] = cache_hit_seen
    result["refresh_requested"] = bool(refresh)
    if persist and result.get("status") != "FAILED" and not str(result.get("status") or "").startswith("BLOCKED"):
        save_snapshot(store, AFF_TABLE, result, source_filename)
    return result
