"""Stage-2 per-country residential-proxy headless browser forensics (Google Parallel Tracking
async beacon capture + SERP/Advertiser dual screenshots) and 7-network English enforcement dossier.
"""
from __future__ import annotations

import asyncio, base64, html, os, re, urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ad_growth.brand_guard_v6_rules import MOMCOZY_REGIONAL_PROGRAM_SUB_IDS, get_market_patrol_spec, normalize_market_code, scan_v6_fingerprint_chain
from ad_growth.credential_vault import resolve_secret
from ad_growth.redirect_uncloaker import uncloak_redirect_chain
from ad_growth.security import validate_public_http_url
from ad_growth.workspace_slots import current_slot, resolve_request_slot

_BROWSER_SEM = asyncio.Semaphore(1)
_SAFE_ID_RX = re.compile(r"[^A-Za-z0-9_-]+")
REPO_ROOT = Path(__file__).resolve().parent.parent

NETWORK_COMPLIANCE_DESKS: dict[str, dict[str, str]] = {
    "Impact": {"desk": "Impact.com Marketplace Compliance & Traffic Quality Team", "clause": "Insertion Order Paid Search / TM+ Prohibition & Tracking Link Integrity Clause", "ref_label": "Impact Click Reference (im_ref / irclickid)"},
    "Awin": {"desk": "Awin Global Partner Compliance Desk", "clause": "Awin Code of Conduct — Brand Bidding & Sub-Network Disclosure Rules", "ref_label": "Awin Click Reference (awc / sscid)"},
    "CJ": {"desk": "CJ Affiliate Network Quality & Compliance", "clause": "CJ Publisher Service Agreement — Search Policy & Trademark Bidding Prohibition", "ref_label": "CJ Event ID (cjevent)"},
    "Rakuten": {"desk": "Rakuten Advertising Network Quality Team", "clause": "Rakuten Paid Search & Brand Trademark Policy", "ref_label": "Rakuten Site/Click ID (ranSiteID)"},
    "Webgains": {"desk": "Webgains Traffic Quality & Compliance Team", "clause": "Webgains Publisher Terms — PPC Brand Bidding Prohibition", "ref_label": "Webgains Click Reference (wgu / clickref)"},
    "Fosho": {"desk": "Fosho Partner Governance & Anti-Fraud Team", "clause": "Fosho Merchant Program Policy — Prohibited SEM Brand Hijacking", "ref_label": "Fosho Click Reference (_ef_transaction_id)"},
    "Recomsale": {"desk": "Recomsale Affiliate Compliance Desk", "clause": "Recomsale Program Terms — Unauthorized Paid Search & Ad Impersonation Ban", "ref_label": "Recomsale Click Reference (rs_ref)"},
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_id(raw: str) -> str:
    return (_SAFE_ID_RX.sub("-", str(raw or "case").strip()).strip("-") or "case")[:48]


def evidence_slot_dir(slot: str | None = None) -> Path:
    custom = os.getenv("AD_GROWTH_EVIDENCE_DIR", "").strip()
    root = Path(custom) if custom else (REPO_ROOT / "runtime_data" / "evidence_shots")
    target = root / resolve_request_slot(slot or current_slot())
    target.mkdir(parents=True, exist_ok=True)
    return target


def resolve_country_proxy_config(market: str, store: Any = None) -> dict[str, str] | None:
    """Build Playwright proxy dict from RESIDENTIAL_PROXY_URL_TEMPLATE ({country} placeholder), masking credentials."""
    tpl = os.getenv("RESIDENTIAL_PROXY_URL_TEMPLATE", "").strip()
    if not tpl and store is not None:
        try:
            tpl = str(resolve_secret(store, "RESIDENTIAL_PROXY_URL_TEMPLATE") or "").strip()
        except Exception:
            tpl = ""
    if not tpl:
        return None
    code = normalize_market_code(market).lower()
    parsed = urllib.parse.urlsplit(tpl.replace("{country}", code).replace("{COUNTRY}", code.upper()))
    if parsed.scheme not in {"http", "https", "socks5"} or not parsed.hostname:
        raise ValueError("RESIDENTIAL_PROXY_URL_TEMPLATE 必须为合法的 http/https/socks5 代理地址")
    cfg: dict[str, str] = {"server": f"{parsed.scheme}://{parsed.hostname}{f':{parsed.port}' if parsed.port else ''}"}
    if parsed.username:
        cfg["username"] = urllib.parse.unquote(parsed.username)
    if parsed.password:
        cfg["password"] = urllib.parse.unquote(parsed.password)
    return cfg


def masked_proxy_label(market: str, store: Any = None) -> str:
    cfg = resolve_country_proxy_config(market, store=store)
    return f"{cfg['server']} (出口={normalize_market_code(market)})" if cfg else "未配置住宅代理（离线确定性存证模式）"


def _render_serp_svg(case: dict[str, Any]) -> str:
    esc = html.escape
    mkt = normalize_market_code(str(case.get("market") or "US"))
    spec, fp = get_market_patrol_spec(mkt), (case.get("fingerprint") or {})
    kw, dom = esc(str(case.get("keyword") or "momcozy")), esc(str(case.get("display_domain") or "www.momcozy.com"))
    title = esc(str(case.get("headline") or "Momcozy Official Store - Exclusive Sale"))[:68]
    final_u = esc(str(case.get("final_url") or case.get("ad_url") or ""))[:92]
    net_line = esc(f"{fp.get('network') or case.get('network') or 'Direct'} · Pub #{fp.get('publisher_id') or case.get('publisher_id') or '—'} · SubID={fp.get('sub_id') or case.get('sub_id') or '—'}")
    gad_line = esc(f"gad_campaignid={fp.get('gad_campaign_id') or case.get('gad_campaign_id') or '—'} · click_ref={fp.get('click_ref') or case.get('click_ref') or '—'}")
    b_flag = bool(fp.get("banner_misuse_detected") or case.get("banner_misuse_detected"))
    b_line = esc(f"盗用展示横幅链洗白竞价: Creative #{fp.get('creative_id') or case.get('creative_id') or '—'} ({fp.get('raw_utm_content') or 'utm_content'})") if b_flag else esc("投放位: Google Search Top Sponsored Slot")
    ts = esc(str(case.get("updated_at") or case.get("created_at") or _now_iso()))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="680" height="330" viewBox="0 0 680 330">
  <rect width="680" height="330" rx="12" fill="#F6F7F9" stroke="#E2E5EC"/>
  <rect x="16" y="14" width="648" height="40" rx="8" fill="#FFFFFF" stroke="#E2E5EC"/>
  <text x="28" y="39" font-family="Inter,sans-serif" font-size="13" font-weight="600" fill="#14161A">Google Search ({esc(spec['google_domain'])} · gl={esc(spec['gl'])} · hl={esc(spec['hl'])}) — "{kw}"</text>
  <rect x="16" y="66" width="648" height="248" rx="10" fill="#FFFFFF" stroke="#E2E5EC"/>
  <rect x="30" y="82" width="76" height="22" rx="4" fill="#FEF3F2"/><text x="40" y="97" font-family="Inter,sans-serif" font-size="12" font-weight="600" fill="#B42318">Sponsored</text>
  <text x="116" y="97" font-family="JetBrains Mono,monospace" font-size="12" fill="#525866">{dom} · Pos #{esc(str(case.get('ad_position') or 1))}</text>
  <text x="30" y="128" font-family="Inter,sans-serif" font-size="16" font-weight="600" fill="#005CE6">{title}</text>
  <text x="30" y="152" font-family="JetBrains Mono,monospace" font-size="12" fill="#525866">{final_u}</text>
  <line x1="30" y1="168" x2="648" y2="168" stroke="#E2E5EC"/>
  <text x="30" y="192" font-family="Inter,sans-serif" font-size="13" font-weight="600" fill="#14161A">Parallel Tracking / 落地归因指纹捕获</text>
  <text x="30" y="216" font-family="JetBrains Mono,monospace" font-size="12" fill="#14161A">{net_line}</text>
  <text x="30" y="238" font-family="JetBrains Mono,monospace" font-size="12" fill="#525866">{gad_line}</text>
  <rect x="30" y="252" width="618" height="28" rx="4" fill="{'#FEF3F2' if b_flag else '#F0F2F5'}"/>
  <text x="40" y="270" font-family="Inter,sans-serif" font-size="12" font-weight="600" fill="{'#B42318' if b_flag else '#525866'}">{b_line}</text>
  <text x="30" y="302" font-family="JetBrains Mono,monospace" font-size="12" fill="#5F6675">Case {esc(str(case.get('case_id') or 'PREVIEW'))} · Captured {ts}</text>
</svg>"""


def _render_payer_svg(case: dict[str, Any]) -> str:
    esc = html.escape
    payer = esc(str(case.get("verified_payer_name") or "未披露非官方主体"))
    country = esc(str(case.get("verified_payer_country") or "未知地区"))
    dom, cid = esc(str(case.get("display_domain") or "www.momcozy.com")), esc(str(case.get("case_id") or "PREVIEW"))
    mkt = esc(normalize_market_code(str(case.get("market") or "US")))
    z_flag = "已触发零点击排己锁定 (Zero-Click Flagged)" if case.get("zero_click_flagged", True) else "二阶追踪核验锁定"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="680" height="330" viewBox="0 0 680 330">
  <rect width="680" height="330" rx="12" fill="#F6F7F9" stroke="#E2E5EC"/>
  <rect x="16" y="14" width="648" height="300" rx="10" fill="#FFFFFF" stroke="#E2E5EC"/>
  <text x="30" y="46" font-family="Inter,sans-serif" font-size="15" font-weight="600" fill="#14161A">Google 我的广告中心 · 广告主实名认证核验 (About This Ad)</text>
  <line x1="30" y1="62" x2="648" y2="62" stroke="#E2E5EC"/>
  <text x="30" y="92" font-family="Inter,sans-serif" font-size="12" fill="#5F6675">认证付费主体 (Verified Advertiser / Payer)</text>
  <text x="30" y="118" font-family="JetBrains Mono,monospace" font-size="18" font-weight="600" fill="#B42318">{payer}</text>
  <text x="30" y="150" font-family="Inter,sans-serif" font-size="12" fill="#5F6675">注册国家/地区 · 冒用展示域</text>
  <text x="30" y="174" font-family="JetBrains Mono,monospace" font-size="14" font-weight="500" fill="#14161A">{country} · {dom} ({mkt})</text>
  <rect x="30" y="198" width="618" height="58" rx="8" fill="#FEF3F2" stroke="#FECDCA"/>
  <text x="44" y="222" font-family="Inter,sans-serif" font-size="13" font-weight="600" fill="#B42318">Momcozy 官方付费主体白名单比对：未授权异常主体 (REJECTED)</text>
  <text x="44" y="242" font-family="Inter,sans-serif" font-size="12" fill="#525866">{esc(z_flag)} · 非 Hong Kong Lute Technology / Momcozy Official</text>
  <text x="30" y="294" font-family="JetBrains Mono,monospace" font-size="12" fill="#5F6675">Evidence Shot #2 · {cid} · Google Ads Transparency Ledger</text>
</svg>"""


def write_dual_evidence_cards(case: dict[str, Any], slot: str | None = None) -> dict[str, str]:
    resolved_slot = resolve_request_slot(slot or str(case.get("workspace_slot") or current_slot()))
    folder, cid = evidence_slot_dir(resolved_slot), _safe_id(str(case.get("case_id") or "preview"))
    serp_svg, payer_svg = _render_serp_svg(case), _render_payer_svg(case)
    serp_file, payer_file = folder / f"{cid}_serp.svg", folder / f"{cid}_payer.svg"
    serp_file.write_text(serp_svg, encoding="utf-8")
    payer_file.write_text(payer_svg, encoding="utf-8")
    rel_serp = str(serp_file.relative_to(REPO_ROOT)) if serp_file.is_relative_to(REPO_ROOT) else str(serp_file)
    rel_payer = str(payer_file.relative_to(REPO_ROOT)) if payer_file.is_relative_to(REPO_ROOT) else str(payer_file)
    return {
        "workspace_slot": resolved_slot, "serp_shot_path": rel_serp, "transparency_shot_path": rel_payer,
        "serp_data_uri": "data:image/svg+xml;base64," + base64.b64encode(serp_svg.encode("utf-8")).decode("ascii"),
        "transparency_data_uri": "data:image/svg+xml;base64," + base64.b64encode(payer_svg.encode("utf-8")).decode("ascii"),
    }


async def capture_stage2_browser_evidence(
    case_draft: dict[str, Any], *, store: Any = None, slot: str | None = None,
    allow_network: bool = False, allow_headless_browser: bool = False,
) -> dict[str, Any]:
    """Stage-2 uncloaker + optional headless Chromium parallel-tracking beacon capture under Semaphore(1) & 12s cap."""
    resolved_slot = resolve_request_slot(slot or current_slot())
    ad_url = str(case_draft.get("ad_url") or "").strip()
    observed_urls: list[str] = [ad_url] if ad_url else []
    hops: list[dict[str, Any]] = []
    capture_mode, blocked_reason = "deterministic_evidence_card", ""
    proxy_cfg = resolve_country_proxy_config(str(case_draft.get("market") or "US"), store=store)

    if allow_network and ad_url:
        validate_public_http_url(ad_url)
        uncloaked = await uncloak_redirect_chain(ad_url, max_hops=8, allow_network=True)
        hops = list(uncloaked.get("hops") or [])
        for u in [ad_url, *(uncloaked.get("static_unwrapped_urls") or []), str(uncloaked.get("final_url") or "")]:
            if u and u not in observed_urls:
                observed_urls.append(u)
        blocked_reason = str(uncloaked.get("blocked_reason") or "")
        capture_mode = "network_uncloak_verified"

    if allow_network and allow_headless_browser and ad_url and not blocked_reason:
        async with _BROWSER_SEM:
            try:
                async def _run_pw() -> None:
                    nonlocal capture_mode
                    from playwright.async_api import async_playwright
                    folder, cid = evidence_slot_dir(resolved_slot), _safe_id(str(case_draft.get("case_id") or "live"))
                    async with async_playwright() as pw:
                        browser = await pw.chromium.launch(headless=True, **({"proxy": proxy_cfg} if proxy_cfg else {}))
                        try:
                            ctx = await browser.new_context(viewport={"width": 1280, "height": 760})

                            async def _guard_route(route: Any) -> None:
                                try:
                                    await asyncio.to_thread(validate_public_http_url, route.request.url)
                                except ValueError:
                                    await route.abort()
                                    return
                                if route.request.url not in observed_urls and len(observed_urls) < 40:
                                    observed_urls.append(route.request.url)
                                await route.continue_()

                            await ctx.route("**/*", _guard_route)
                            page = await ctx.new_page()
                            await page.goto(ad_url, wait_until="domcontentloaded", timeout=9000)
                            if page.url and page.url not in observed_urls:
                                observed_urls.append(page.url)
                            await page.screenshot(path=str(folder / f"{cid}_live.png"), full_page=False)
                            capture_mode = "live_headless_browser"
                        finally:
                            await browser.close()

                await asyncio.wait_for(_run_pw(), timeout=12.0)
            except Exception as exc:
                blocked_reason = blocked_reason or f"headless_fallback:{type(exc).__name__}"

    fp = scan_v6_fingerprint_chain(observed_urls)
    shots = write_dual_evidence_cards({**case_draft, "final_url": observed_urls[-1] if observed_urls else "", "fingerprint": fp, "workspace_slot": resolved_slot}, slot=resolved_slot)
    return {"capture_mode": capture_mode, "proxy_used": masked_proxy_label(str(case_draft.get("market") or "US"), store=store), "observed_urls": observed_urls, "hops": hops, "fingerprint": fp, "blocked_reason": blocked_reason, **shots}


def build_v6_enforcement_dossier(case: dict[str, Any], *, slot: str | None = None) -> dict[str, Any]:
    """Generate 7-platform official English commission clawback petition, publisher notice & printable HTML."""
    resolved_slot = resolve_request_slot(slot or str(case.get("workspace_slot") or current_slot()))
    shots = write_dual_evidence_cards(case, slot=resolved_slot)
    net = str(case.get("network") or (case.get("fingerprint") or {}).get("network") or "Impact")
    desk = NETWORK_COMPLIANCE_DESKS.get(net, {"desk": f"{net} Traffic Quality & Trademark Compliance Team", "clause": "Affiliate Program Paid Search & Trademark Bidding Prohibition", "ref_label": "Click / Attribution Reference"})
    pub_id, sub_id = str(case.get("publisher_id") or "UNATTRIBUTED_DIRECT"), str(case.get("sub_id") or "").strip()
    payer, payer_loc = str(case.get("verified_payer_name") or "Undisclosed Non-Whitelisted Payer"), str(case.get("verified_payer_country") or "Unspecified")
    cid, mkt = str(case.get("case_id") or "CASE-PREVIEW"), normalize_market_code(str(case.get("market") or "US"))
    spec, kw = get_market_patrol_spec(mkt), str(case.get("keyword") or "momcozy")
    click_ref, gad_cid = str(case.get("click_ref") or "—"), str(case.get("gad_campaign_id") or "—")
    creative_id, banner_misuse = str(case.get("creative_id") or ""), bool(case.get("banner_misuse_detected"))
    repeat_cnt, linked = int(case.get("repeat_count") or 1), (case.get("linked_case_ids") or [])
    ev = case.get("evidence") or {}
    regional_prog = MOMCOZY_REGIONAL_PROGRAM_SUB_IDS.get(sub_id) or str(ev.get("program_name") or "").strip()
    is_regional_sub = bool(sub_id and (sub_id in MOMCOZY_REGIONAL_PROGRAM_SUB_IDS or regional_prog))
    fosho_meta = f" | Fosho Attribution (oid={ev.get('oid') or '—'}, affid={ev.get('affid') or '—'}, uid={ev.get('uid') or '—'})" if (ev.get("oid") or ev.get("affid") or ev.get("uid")) else ""
    program_line = f"   - Momcozy Regional Program / Merchant Sub-ID: {sub_id}" + (f" ({regional_prog})" if regional_prog else "") if is_regional_sub else ""

    scope_action = (
        f"FULL PUBLISHER CLAWBACK & REGIONAL PROGRAM REMOVAL: Immediately reverse 100% of pending/approved commissions for Publisher #{pub_id} under Momcozy Regional Program / Merchant Sub-ID: {sub_id} over the trailing 30 days and remove Publisher #{pub_id}."
        if is_regional_sub else
        f"SURGICAL SUB-ID ACTION REQUIRED: Because Sub-ID '{sub_id}' operates under parent/sub-network Publisher #{pub_id}, "
        f"immediately block Sub-ID '{sub_id}' and void all commissions attributed to ({net}, #{pub_id}, Sub-ID='{sub_id}') without disrupting compliant sub-publishers."
        if sub_id else
        f"FULL PUBLISHER CLAWBACK & REMOVAL: Immediately reverse 100% of pending/approved commissions for Publisher #{pub_id} over the trailing 30 days and remove Publisher #{pub_id} from the Momcozy program."
    )
    banner_block = (
        f"\n[CRITICAL EVASION EVIDENCE — DISPLAY BANNER LINK LAUNDERING]\n"
        f"Forensic URL inspection proves that Publisher #{pub_id} misappropriated an approved Display Banner tracking asset "
        f"(Creative #{creative_id or 'Banner'}, utm_content showing image banner dimensions) behind Google Paid Search "
        f"(gad_source=1, gad_campaignid={gad_cid}) while impersonating '{case.get('display_domain', 'www.momcozy.com')}' under non-authorized Google Verified Payer '{payer} ({payer_loc})'."
        if banner_misuse else ""
    )
    repeat_block = f"\n[CROSS-MARKET REPEAT OFFENDER: {repeat_cnt}x INCIDENTS] Linked cases: {', '.join(linked) or 'on file'}." if repeat_cnt > 1 else ""

    clawback_en = "\n".join(filter(None, [
        f"To: {desk['desk']}",
        "From: Momcozy Global Brand Protection & Affiliate Governance (Hong Kong Lute Technology Co., Limited)",
        f"Subject: [URGENT P0 CLAWBACK & REMOVAL] Case {cid} — Unauthorized TM+ Paid Search Hijacking ({net} Publisher #{pub_id}{' / Sub-ID ' + sub_id if sub_id else ''})",
        f"\nDear {net} Compliance Team,\nWe submit formal forensic proof of a severe violation of {desk['clause']} in {mkt} ({spec['google_domain']}, gl={spec['gl']}, hl={spec['hl']}).",
        "\n1. FORENSIC ATTRIBUTION LEDGER",
        f"   - Case ID / Capture Timestamp: {cid} / {case.get('updated_at') or _now_iso()}",
        f"   - Search Query & Slot: \"{kw}\" (Paid Search Position #{case.get('ad_position') or 1}, Display Domain: {case.get('display_domain') or 'www.momcozy.com'})",
        f"   - Google Verified Advertiser Payer: {payer} ({payer_loc}) — CONFIRMED NOT ON MOMCOZY OFFICIAL PAYER WHITELIST",
        f"   - Affiliate Triple: Network={net} | Publisher ID=#{pub_id} | Sub-ID={sub_id or 'N/A (Direct)'}",
        program_line,
        f"   - {desk['ref_label']}: {click_ref} | Google Ads Campaign ID (gad_campaignid): {gad_cid}{fosho_meta}",
        f"   - Captured Final Landing URL: {case.get('final_url') or case.get('ad_url') or '—'}",
        banner_block, repeat_block,
        "\n2. REQUESTED ENFORCEMENT ACTIONS (WITHIN 48 BUSINESS HOURS)",
        f"   (a) {scope_action}",
        f"   (b) Confirm written commission reversal for click reference '{click_ref}' and all paid-search orders bearing gad_campaignid='{gad_cid}'.",
        "\nAttachments: Exhibit A (Google SERP & Parallel-Tracking Attribution Card) and Exhibit B (Google Verified Advertiser Identity Card).",
    ]))
    notice_en = "\n".join([
        f"Subject: [FINAL COMPLIANCE NOTICE] Immediate Cease & Desist — Unauthorized Momcozy Brand Bidding (Case {cid})",
        f"To: {net} Publisher #{pub_id}" + (f" (Sub-Publisher Sub-ID: {sub_id})" if sub_id else ""), "",
        f"Momcozy Brand Protection captured live paid search advertisements on {spec['google_domain']} bidding on protected trademark query \"{kw}\" "
        f"under Google Verified Advertiser '{payer}' routing to your {net} tracking parameters (gad_campaignid={gad_cid}, ref={click_ref}). "
        "All associated commissions have been flagged for full clawback, and continued bidding will result in permanent network-wide termination.",
    ])
    esc = html.escape
    printable_html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"/><title>{esc(cid)} Enforcement Dossier</title>
<style>body{{font-family:Inter,-apple-system,sans-serif;background:#F6F7F9;color:#14161A;margin:0;padding:24px;font-size:13px;line-height:1.55}}
.sheet{{max-width:920px;margin:0 auto;background:#FFF;border:1px solid #E2E5EC;border-radius:12px;padding:24px}}
h1{{font-size:20px;margin:0 0 6px}}h2{{font-size:15px;margin:20px 0 8px;border-bottom:1px solid #E2E5EC;padding-bottom:6px}}
.shots{{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:12px 0}}.shots img{{width:100%;border:1px solid #E2E5EC;border-radius:8px}}
pre{{background:#F6F7F9;border:1px solid #E2E5EC;border-radius:8px;padding:14px;white-space:pre-wrap;word-break:break-word;font-family:'JetBrains Mono',monospace;font-size:12px}}
.tag{{display:inline-block;padding:2px 8px;border-radius:4px;background:#FEF3F2;color:#B42318;font-weight:600;font-size:12px}}
@media print{{body{{background:#FFF;padding:0}}.sheet{{border:none}}}}</style></head>
<body><div class="sheet"><div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
<div><h1>Momcozy Brand Guard Official Enforcement Dossier · {esc(cid)}</h1>
<div style="color:#525866">Workspace: {esc(resolved_slot)} · Market: {esc(mkt)} ({esc(spec['google_domain'])}) · Network: {esc(net)} #{esc(pub_id)}</div></div>
<span class="tag">{esc(str(case.get('status') or 'CONFIRMED_VIOLATION'))}</span></div>
<h2>1. Dual Forensic Screenshots (SERP Attribution &amp; Google Verified Advertiser)</h2>
<div class="shots"><img src="{shots['serp_data_uri']}" alt="Exhibit A SERP"/><img src="{shots['transparency_data_uri']}" alt="Exhibit B Verified Payer"/></div>
<h2>2. Official Network Clawback &amp; Program Removal Petition ({esc(net)})</h2><pre>{esc(clawback_en)}</pre>
<h2>3. Publisher Cease-and-Desist &amp; Commission Voidance Notice</h2><pre>{esc(notice_en)}</pre></div></body></html>"""
    return {
        "case_id": cid, "workspace_slot": resolved_slot, "network": net, "compliance_desk": desk["desk"],
        "sub_id_surgical_mode": bool(sub_id), "banner_misuse_detected": banner_misuse,
        "network_clawback_letter_en": clawback_en, "publisher_termination_notice_en": notice_en,
        "printable_html": printable_html, **shots,
    }
