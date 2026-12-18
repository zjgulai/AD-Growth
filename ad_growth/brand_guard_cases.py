"""Workspace-slot isolated 5-state Brand Guard Case Engine: (network, publisher_id, sub_id)
parent-account protection, cross-market repeat-offender linking, clawback ROI ledger & safe alerts.
"""
from __future__ import annotations

import csv, io, json, math, uuid
from datetime import datetime, timezone
from typing import Any

from ad_growth import data_hub_store as hub
from ad_growth.brand_guard_evidence import build_v6_enforcement_dossier, capture_stage2_browser_evidence
from ad_growth.brand_guard_v6_rules import MARKET_PATROL_CONFIG, MOMCOZY_7_NETWORKS, MOMCOZY_REGIONAL_PROGRAM_SUB_IDS, NINE_MARKETS, normalize_market_code, scan_v6_fingerprint_chain, triage_serp_ad_zero_click
from ad_growth.data_router import execute_routed_collection
from ad_growth.data_router_budget import monthly_budget_exceeded
from ad_growth.db_lock import DB_WRITE_LOCK
from ad_growth.security import safe_fetch_bytes, validate_public_http_url
from ad_growth.workspace_slots import current_slot

CASES_TABLE = "brand_guard_cases"
CASE_STATES: dict[str, str] = {"PENDING_VERIFY": "待人工复核", "CONFIRMED_VIOLATION": "确认违规", "NOTICE_SENT": "已发警告/申诉中", "CLAWBACK_RESOLVED": "已追回清退", "WHITELIST_DISMISSED": "误报加白"}
VIOLATION_LABELS: dict[str, str] = {"P0_AD_HIJACKING_DIRECT": "P0 直跳劫持", "P0_AFFILIATE_TM_HIJACK": "P0 联盟劫持", "P1_UNAUTHORIZED_RESELLER_SHOPPING": "P1 购物卡乱价", "P1_SUSPICIOUS_NEEDS_UNCLOAK": "P1 可疑待核", "P2_COMPETITOR_CONQUEST_LEGAL": "P2 竞品买词"}
_CASE_COLS = ("case_id", "workspace_slot", "status", "severity", "violation_type", "market", "keyword", "ad_position", "ad_slot_type", "display_domain", "ad_url", "final_url", "headline", "price_text", "verified_payer_name", "verified_payer_country", "zero_click_flagged", "network", "publisher_id", "sub_id", "parent_account_protected", "click_ref", "gad_campaign_id", "banner_misuse_detected", "creative_id", "repeat_count", "linked_case_ids_json", "est_bleed_usd", "recovered_usd", "serp_shot_path", "transparency_shot_path", "evidence_json", "created_at", "updated_at")
_TIAN_LP = "https://momcozy.com/pages/mothers-day-sale?utm_source=impact_radius&utm_medium=affiliate&utm_campaign=2501885&utm_content=920*300.jpg_2939095&im_ref=IM-9928173-US&gad_source=1&gad_campaignid=24584705420"
_DEMO_SPECS: tuple[tuple[Any, ...], ...] = (
    ("CASE-202612-0018", "CONFIRMED_VIOLATION", "P0", "P0_AD_HIJACKING_DIRECT", "US", "momcozy", 1, "text_ad", "www.momcozy.com", _TIAN_LP, "Momcozy Official Store - Up to 30% Off Sitewide", "", "TIAN, YU", "中国", "Impact", "2501885", "", "IM-9928173-US", "24584705420", True, "2939095", 3, ["CASE-202612-0011", "CASE-202612-0015"], 1860.0, 0.0, "盗用母亲节展示横幅 #2939095 掩护 Google 搜索品牌词直跳竞价"),
    ("CASE-202612-0015", "NOTICE_SENT", "P0", "P0_AD_HIJACKING_DIRECT", "DE", "momcozy milchpumpe", 1, "text_ad", "de.momcozy.com", "https://www.awin1.com/cread.php?awinmid=31000&awinaffid=774120&clickref=de_sem&ued=https%3A%2F%2Fde.momcozy.com%3Fgad_source%3D1%26gad_campaignid%3D24584705420", "Momcozy Offizieller Shop - Milchpumpe M5 Rabatt", "", "TIAN, YU", "中国", "Awin", "774120", "de_sem", "de_sem", "24584705420", False, "", 3, ["CASE-202612-0011", "CASE-202612-0018"], 890.0, 0.0, "同一付费主体 TIAN, YU 与同 gad_campaignid 跨国窜投德国站"),
    ("CASE-202612-0011", "PENDING_VERIFY", "P0", "P0_AFFILIATE_TM_HIJACK", "UK", "momcozy m9 discount", 2, "text_ad", "uk.momcozy.com", "https://track.webgains.com/click.html?wgcampaignid=154920&wgprogramid=11890&clickref=sub_uk_99&wgtarget=https%3A%2F%2Fuk.momcozy.com", "Momcozy UK Promo - Save 25% Today", "", "CouponArb Media Ltd", "英国", "Webgains", "154920", "sub_uk_99", "sub_uk_99", "24584705420", False, "", 3, ["CASE-202612-0015", "CASE-202612-0018"], 640.0, 0.0, "Webgains 二级联盟子号违规，精准封禁 Sub-ID sub_uk_99 保护母号 #154920"),
    ("CASE-202612-0009", "PENDING_VERIFY", "P0", "P0_AFFILIATE_TM_HIJACK", "PL", "momcozy laktator", 1, "text_ad", "momcozy.com", "https://momcozy.com/products/m5?utm_source=fosho_network&aff_id=FS3091&sub_id=pl_sem_04&foshoref=FSH-8821&gad_source=1", "Momcozy M5 Laktator - Oficjalna Promocja", "", "Vistula Deals Sp. z o.o.", "波兰", "Fosho", "FS3091", "pl_sem_04", "FSH-8821", "24600112233", False, "", 1, [], 410.0, 0.0, "波兰本土语 gl=pl/hl=pl 捕获 Fosho 子号抢投"),
    ("CASE-202612-0006", "CLAWBACK_RESOLVED", "P0", "P0_AFFILIATE_TM_HIJACK", "IT", "momcozy tiralatte", 1, "text_ad", "momcozy.com", "https://momcozy.com/?utm_source=recomsale&pub_id=RC512&rc_ref=RCS-77410&gad_source=1", "Momcozy Italia - Sconto Ufficiale", "", "Milano Performance SRL", "意大利", "Recomsale", "RC512", "", "RCS-77410", "24119900211", False, "", 1, [], 940.0, 940.0, "Recomsale 平台已完成 30 天违规佣金全额冲回并清退该客"),
    ("CASE-202612-0004", "CONFIRMED_VIOLATION", "P1", "P1_UNAUTHORIZED_RESELLER_SHOPPING", "CA", "momcozy m5", 1, "shopping_card", "desertcart.ca", "https://www.desertcart.ca/products/momcozy-m5-wearable", "Momcozy M5 Hands-Free Breast Pump", "$289.00", "Desertcart Cross-Border", "阿联酋", "Shopping 渠道乱价", "desertcart.ca", "", "—", "", False, "", 1, [], 320.0, 0.0, "Google 主搜购物卡未授权跨境倒卖高溢价乱价 ($289 vs 官方基准 $199)"),
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_brand_cases_table(store: Any) -> None:
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(
            f"CREATE TABLE IF NOT EXISTS {CASES_TABLE} ("
            "case_id VARCHAR PRIMARY KEY, workspace_slot VARCHAR, status VARCHAR, severity VARCHAR, "
            "violation_type VARCHAR, market VARCHAR, keyword VARCHAR, ad_position INTEGER, "
            "ad_slot_type VARCHAR, display_domain VARCHAR, ad_url VARCHAR, final_url VARCHAR, "
            "headline VARCHAR, price_text VARCHAR, verified_payer_name VARCHAR, verified_payer_country VARCHAR, "
            "zero_click_flagged BOOLEAN, network VARCHAR, publisher_id VARCHAR, sub_id VARCHAR, "
            "parent_account_protected BOOLEAN, click_ref VARCHAR, gad_campaign_id VARCHAR, "
            "banner_misuse_detected BOOLEAN, creative_id VARCHAR, repeat_count INTEGER, "
            "linked_case_ids_json VARCHAR, est_bleed_usd DOUBLE, recovered_usd DOUBLE, "
            "serp_shot_path VARCHAR, transparency_shot_path VARCHAR, evidence_json VARCHAR, "
            "created_at VARCHAR, updated_at VARCHAR)"
        )


def _decorate_case(case: dict[str, Any]) -> dict[str, Any]:
    out = dict(case)
    out["status_label"] = CASE_STATES.get(str(out.get("status") or ""), "待人工复核")
    out["violation_label"] = VIOLATION_LABELS.get(str(out.get("violation_type") or ""), "品牌词异常")
    spec = MARKET_PATROL_CONFIG.get(str(out.get("market") or "US"), MARKET_PATROL_CONFIG["US"])
    out["market_tier"], out["market_label"] = spec["tier"], spec["label"]
    return out


def _demo_benchmark_cases(slot: str) -> list[dict[str, Any]]:
    ts = "2026-12-18T08:00:00Z"
    rows = []
    for cid, st, sev, vtype, mkt, kw, pos, stype, dom, url, title, price, payer, ctry, net, pub, sub, ref, gad, bmis, crid, rep, linked, bleed, rec, note in _DEMO_SPECS:
        rows.append(_decorate_case({
            "case_id": cid, "workspace_slot": slot, "status": st, "severity": sev, "violation_type": vtype,
            "market": mkt, "keyword": kw, "ad_position": pos, "ad_slot_type": stype, "display_domain": dom,
            "ad_url": url, "final_url": url, "headline": title, "price_text": price, "verified_payer_name": payer,
            "verified_payer_country": ctry, "zero_click_flagged": True, "network": net, "publisher_id": pub,
            "sub_id": sub, "parent_account_protected": bool(sub), "click_ref": ref, "gad_campaign_id": gad,
            "banner_misuse_detected": bmis, "creative_id": crid, "repeat_count": rep, "linked_case_ids": list(linked),
            "est_bleed_usd": bleed, "recovered_usd": rec, "serp_shot_path": "", "transparency_shot_path": "",
            "evidence": {"raw_utm_content": "920*300.jpg_2939095" if bmis else "", "note": note},
            "created_at": ts, "updated_at": ts,
        }))
    return rows


def _row_to_case(row: tuple[Any, ...]) -> dict[str, Any]:
    raw = dict(zip(_CASE_COLS, row))
    raw["linked_case_ids"] = json.loads(raw.pop("linked_case_ids_json") or "[]")
    raw["evidence"] = json.loads(raw.pop("evidence_json") or "{}")
    return _decorate_case(raw)


def _fetch_persisted_cases(store: Any) -> list[dict[str, Any]]:
    ensure_brand_cases_table(store)
    with store._conn() as con:
        rows = con.execute(f"SELECT * FROM {CASES_TABLE} ORDER BY updated_at DESC, case_id DESC").fetchall()
    return [_row_to_case(r) for r in rows]


def _insert_case_row(con: Any, c: dict[str, Any]) -> None:
    con.execute(
        f"INSERT OR REPLACE INTO {CASES_TABLE} VALUES ({','.join(['?'] * 34)})",
        [
            c["case_id"], c["workspace_slot"], c["status"], c["severity"], c["violation_type"], c["market"],
            c["keyword"], int(c.get("ad_position") or 1), c["ad_slot_type"], c["display_domain"], c["ad_url"],
            c["final_url"], c["headline"], c.get("price_text", ""), c["verified_payer_name"],
            c["verified_payer_country"], bool(c["zero_click_flagged"]), c["network"], c["publisher_id"],
            c["sub_id"], bool(c["parent_account_protected"]), c["click_ref"], c["gad_campaign_id"],
            bool(c["banner_misuse_detected"]), c["creative_id"], int(c["repeat_count"]),
            json.dumps(c.get("linked_case_ids") or [], ensure_ascii=False), float(c.get("est_bleed_usd") or 0.0),
            float(c.get("recovered_usd") or 0.0), c.get("serp_shot_path", ""), c.get("transparency_shot_path", ""),
            json.dumps(c.get("evidence") or {}, ensure_ascii=False), c["created_at"], c["updated_at"],
        ],
    )


def _same_actor(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a.get("status") == "WHITELIST_DISMISSED" or b.get("status") == "WHITELIST_DISMISSED":
        return False
    na, pa, sa = str(a.get("network") or "").lower(), str(a.get("publisher_id") or "").lower(), str(a.get("sub_id") or "").strip()
    nb, pb, sb = str(b.get("network") or "").lower(), str(b.get("publisher_id") or "").lower(), str(b.get("sub_id") or "").strip()
    if na and pa and na not in {"direct", "shopping 渠道乱价"} and (na, pa) == (nb, pb):
        if sa.lower() == sb.lower() or not sa or not sb or sa in MOMCOZY_REGIONAL_PROGRAM_SUB_IDS or sb in MOMCOZY_REGIONAL_PROGRAM_SUB_IDS:
            return True
    ga, gb = str(a.get("gad_campaign_id") or "").strip(), str(b.get("gad_campaign_id") or "").strip()
    if ga and ga != "—" and ga == gb:
        return True
    va, vb = str(a.get("verified_payer_name") or "").strip().lower(), str(b.get("verified_payer_name") or "").strip().lower()
    return bool(va and va not in {"—", "unknown", "未披露"} and va == vb)


async def ingest_ad_observation_to_case(
    store: Any, payload: dict[str, Any], *, allow_network: bool = False, allow_headless_browser: bool = False,
) -> dict[str, Any]:
    """Run Stage-1 zero-click triage -> optional Stage-2 browser forensics -> persist 5-state case with repeat linking."""
    triage = triage_serp_ad_zero_click(store, payload)
    if triage["triage_verdict"] in {"OFFICIAL_CLEAN", "P2_COMPETITOR_CONQUEST_LEGAL"}:
        return {
            "status": "SKIPPED_OFFICIAL_CLEAN" if triage["triage_verdict"] == "OFFICIAL_CLEAN" else "SKIPPED_LEGAL_CONQUEST",
            "case_created": False, "zero_click_saved": True, "stage2_browser_invoked": False, "triage": triage,
        }
    slot, now = current_slot(), _now_iso()
    case_id = str(payload.get("case_id") or f"CASE-{datetime.now(timezone.utc).strftime('%Y%m')}-{uuid.uuid4().hex[:6].upper()}")
    ad_url = str(payload.get("ad_url") or payload.get("url") or "").strip()
    final_url = str(payload.get("final_url") or ad_url).strip()
    fp = scan_v6_fingerprint_chain([u for u in (ad_url, final_url) if u])
    draft = {
        "case_id": case_id, "workspace_slot": slot, "market": triage["market"],
        "keyword": str(payload.get("keyword") or "momcozy").strip(),
        "ad_position": int(payload.get("position") or payload.get("ad_position") or 1),
        "ad_slot_type": str(payload.get("ad_slot_type") or "text_ad").strip().lower(),
        "display_domain": triage["display_domain"], "ad_url": ad_url, "final_url": final_url,
        "headline": str(payload.get("headline") or payload.get("title") or "Momcozy Sponsored Ad").strip(),
        "price_text": str(payload.get("price_text") or "").strip(),
        "verified_payer_name": str(payload.get("verified_payer_name") or payload.get("seller_name") or "").strip(),
        "verified_payer_country": str(payload.get("verified_payer_country") or "").strip(),
        "zero_click_flagged": bool(triage["zero_click_flagged"]), "fingerprint": fp, "created_at": now, "updated_at": now,
    }
    stage2 = await capture_stage2_browser_evidence(draft, store=store, slot=slot, allow_network=bool(allow_network and triage["needs_stage2_uncloak"]), allow_headless_browser=bool(allow_headless_browser and triage["needs_stage2_uncloak"]))
    mfp = stage2["fingerprint"] if stage2["fingerprint"].get("is_affiliate") else fp
    vtype = "P0_AFFILIATE_TM_HIJACK" if triage["triage_verdict"] == "P1_SUSPICIOUS_NEEDS_UNCLOAK" and mfp.get("is_affiliate") else triage["triage_verdict"]
    sev = "P0" if vtype.startswith("P0") else "P1"
    network = mfp.get("network") or ("Shopping 渠道乱价" if draft["ad_slot_type"] == "shopping_card" else "Direct")
    pub_id = mfp.get("publisher_id") or (draft["display_domain"] if draft["ad_slot_type"] == "shopping_card" else "")
    sub_id = str(mfp.get("sub_id") or payload.get("sub_id") or "").strip()
    case = {
        **draft, "severity": sev, "violation_type": vtype,
        "status": str(payload.get("status") or ("CONFIRMED_VIOLATION" if sev == "P0" and (mfp.get("is_affiliate") or draft["verified_payer_name"]) else "PENDING_VERIFY")),
        "final_url": (stage2["observed_urls"][-1] if stage2["observed_urls"] else final_url),
        "network": network, "publisher_id": pub_id, "sub_id": sub_id, "parent_account_protected": bool(sub_id),
        "click_ref": str(mfp.get("click_ref") or payload.get("click_ref") or ""), "gad_campaign_id": str(mfp.get("gad_campaign_id") or payload.get("gad_campaign_id") or ""),
        "banner_misuse_detected": bool(mfp.get("banner_misuse_detected")), "creative_id": str(mfp.get("creative_id") or ""),
        "repeat_count": 1, "linked_case_ids": [], "est_bleed_usd": float(payload.get("est_bleed_usd") or triage["est_monthly_bleed_usd"] or 420.0),
        "recovered_usd": 0.0, "serp_shot_path": stage2["serp_shot_path"], "transparency_shot_path": stage2["transparency_shot_path"],
        "evidence": {"triage_reason": triage["triage_reason"], "price_anomaly_note": triage["price_anomaly_note"], "capture_mode": stage2["capture_mode"], "proxy_used": stage2["proxy_used"], "observed_urls": stage2["observed_urls"], "raw_utm_content": mfp.get("raw_utm_content", ""), "program_name": mfp.get("program_name", ""), "oid": mfp.get("oid", ""), "affid": mfp.get("affid", ""), "uid": mfp.get("uid", ""), "note": str(payload.get("note") or triage["triage_reason"])},
    }
    existing = _fetch_persisted_cases(store)
    by_id = {r["case_id"]: r for r in existing if r["case_id"] != case_id and r.get("status") != "WHITELIST_DISMISSED"}
    seed_ids = {cid for cid, r in by_id.items() if _same_actor(case, r)}
    frontier = list(seed_ids)
    while frontier:
        cur = by_id[frontier.pop()]
        for pid, peer in by_id.items():
            if pid not in seed_ids and (pid in (cur.get("linked_case_ids") or []) or _same_actor(cur, peer)):
                seed_ids.add(pid)
                frontier.append(pid)
    cluster = [by_id[cid] for cid in seed_ids]
    all_ids = sorted(seed_ids | {case_id})
    case["repeat_count"], case["linked_case_ids"] = len(all_ids), [cid for cid in all_ids if cid != case_id]
    with DB_WRITE_LOCK, store._conn() as con:
        _insert_case_row(con, case)
        for prev in cluster:
            peers = [cid for cid in all_ids if cid != prev["case_id"]]
            con.execute(f"UPDATE {CASES_TABLE} SET repeat_count=?, linked_case_ids_json=?, updated_at=? WHERE case_id=?", [len(all_ids), json.dumps(peers, ensure_ascii=False), now, prev["case_id"]])
    return {"status": "CASE_CREATED", "case_created": True, "zero_click_saved": not bool(allow_network), "stage2_browser_invoked": stage2["capture_mode"] == "live_headless_browser", "case": _decorate_case(case), "triage": triage}


def list_brand_cases(store: Any, *, market: str = "ALL", network: str = "ALL", status: str = "ALL", severity: str = "ALL") -> dict[str, Any]:
    slot, persisted = current_slot(), _fetch_persisted_cases(store)
    source_mode, all_cases = ("persisted_workspace_cases", persisted) if persisted else ("demo_sandbox_benchmark", _demo_benchmark_cases(slot))
    mkt_f = "" if market.upper() in {"", "ALL"} else normalize_market_code(market)
    net_f, st_f, sev_f = ("" if v.upper() in {"", "ALL"} else v.strip() for v in (network, status, severity))
    filtered = [c for c in all_cases if (not mkt_f or c["market"] == mkt_f) and (not net_f or c["network"].lower() == net_f.lower()) and (not st_f or c["status"] == st_f.upper()) and (not sev_f or c["severity"] == sev_f.upper())]
    active = [c for c in all_cases if c["status"] != "WHITELIST_DISMISSED"]
    repeats = sorted([c for c in active if int(c["repeat_count"]) > 1], key=lambda x: (-int(x["repeat_count"]), -float(x["est_bleed_usd"])))[:5]
    kpis = {
        "active_p0_count": sum(1 for c in active if c["severity"] == "P0" and c["status"] != "CLAWBACK_RESOLVED"),
        "zero_click_flagged_count": sum(1 for c in active if c["zero_click_flagged"]),
        "est_monthly_bleed_usd": round(sum(float(c["est_bleed_usd"]) for c in active if c["status"] != "CLAWBACK_RESOLVED"), 2),
        "recovered_clawback_usd": round(sum(float(c["recovered_usd"]) for c in all_cases if c["status"] == "CLAWBACK_RESOLVED"), 2),
        "banner_laundering_count": sum(1 for c in active if c["banner_misuse_detected"]),
        "sub_id_surgical_count": sum(1 for c in active if c["parent_account_protected"]),
    }
    return {
        "status": "OK", "workspace_slot": slot, "data_source_mode": source_mode, "cases": filtered, "total_count": len(filtered),
        "kpis": kpis, "by_market": {m: sum(1 for c in active if c["market"] == m) for m in NINE_MARKETS},
        "by_network": {n: sum(1 for c in active if c["network"].lower() == n.lower()) for n in MOMCOZY_7_NETWORKS},
        "repeat_offenders": [{"case_id": c["case_id"], "network": c["network"], "publisher_id": c["publisher_id"], "verified_payer_name": c["verified_payer_name"], "repeat_count": c["repeat_count"], "market": c["market"]} for c in repeats],
        "states": CASE_STATES,
    }


def get_brand_case_or_demo(store: Any, case_id: str) -> dict[str, Any] | None:
    persisted = _fetch_persisted_cases(store)
    pool = persisted if persisted else _demo_benchmark_cases(current_slot())
    return next((r for r in pool if r["case_id"] == case_id), None)


def transition_brand_case(store: Any, case_id: str, *, new_status: str, recovered_usd: float | None = None, note: str = "") -> dict[str, Any]:
    target = str(new_status or "").strip().upper()
    if target not in CASE_STATES:
        raise ValueError(f"status 必须属于五态枚举: {', '.join(CASE_STATES)}")
    if recovered_usd is not None and (isinstance(recovered_usd, bool) or not math.isfinite(float(recovered_usd)) or float(recovered_usd) < 0.0):
        raise ValueError("recovered_usd 必须为 >= 0 的有限数值")
    persisted = _fetch_persisted_cases(store)
    if not persisted:
        demos = _demo_benchmark_cases(current_slot())
        if any(d["case_id"] == case_id for d in demos):
            with DB_WRITE_LOCK, store._conn() as con:
                for d in demos:
                    _insert_case_row(con, d)
            persisted = _fetch_persisted_cases(store)
    match = next((c for c in persisted if c["case_id"] == case_id), None)
    if match is None:
        raise KeyError(f"未找到工单: {case_id}")
    now = _now_iso()
    rec_val = 0.0 if target == "WHITELIST_DISMISSED" else (float(recovered_usd) if recovered_usd is not None else float(match["recovered_usd"]))
    ev = {**(match.get("evidence") or {}), "last_transition_at": now}
    if note.strip():
        ev["last_transition_note"] = note.strip()
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(f"UPDATE {CASES_TABLE} SET status=?, recovered_usd=?, evidence_json=?, updated_at=? WHERE case_id=?", [target, round(rec_val, 2), json.dumps(ev, ensure_ascii=False), now, case_id])
    return get_brand_case_or_demo(store, case_id)  # type: ignore[return-value]


def export_brand_cases_csv(store: Any) -> bytes:
    buf = io.StringIO()
    cols = ["case_id", "workspace_slot", "status", "severity", "violation_type", "market", "keyword", "display_domain", "verified_payer_name", "verified_payer_country", "network", "publisher_id", "sub_id", "parent_account_protected", "click_ref", "gad_campaign_id", "banner_misuse_detected", "creative_id", "repeat_count", "est_bleed_usd", "recovered_usd", "final_url", "updated_at"]
    writer = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(list_brand_cases(store)["cases"])
    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")


async def dispatch_brand_case_alert(store: Any, *, case_id: str = "", webhook_url: str = "", dry_run: bool = True) -> dict[str, Any]:
    listing = list_brand_cases(store)
    focus = get_brand_case_or_demo(store, case_id) if case_id else (listing["cases"][0] if listing["cases"] else None)
    dossier = build_v6_enforcement_dossier(focus) if focus else {}
    title = f"【Brand Guard P0 抓捕】{focus['case_id']} · {focus['market']} · {focus['network']} #{focus['publisher_id'] or 'Direct'}" if focus else "【Brand Guard 9国巡检摘要】当前无未决 P0 违规工单"
    md = (
        f"- 实名付费方: **{focus['verified_payer_name'] or '—'}** ({focus['verified_payer_country'] or '—'})\n"
        f"- 归因三元组: `{focus['network']} / #{focus['publisher_id'] or '—'} / SubID={focus['sub_id'] or 'Direct'}`\n"
        f"- 盗用横幅洗白: `{'是 (Creative #' + focus['creative_id'] + ')' if focus['banner_misuse_detected'] else '否'}` · 累犯 `{focus['repeat_count']} 次`\n"
        f"- 预估月止损: **${focus['est_bleed_usd']:,.2f}** · 已追回 **${listing['kpis']['recovered_clawback_usd']:,.2f}**"
        if focus else "9 国 7 平台巡检正常。"
    )
    feishu_card = {"msg_type": "interactive", "card": {"header": {"template": "red", "title": {"tag": "plain_text", "content": title}}, "elements": [{"tag": "markdown", "content": md}]}}
    teams_card = {"@type": "MessageCard", "themeColor": "B42318", "summary": title, "title": title, "text": md}
    email_digest = {"subject": title, "body_en": dossier.get("network_clawback_letter_en", md)}
    if dry_run or not webhook_url.strip():
        return {"status": "preview_only", "dry_run": True, "feishu_card": feishu_card, "teams_card": teams_card, "email_digest": email_digest}
    validate_public_http_url(webhook_url.strip())
    body, _ = await safe_fetch_bytes(webhook_url.strip(), method="POST", json_payload=feishu_card, max_redirects=1)
    return {"status": "dispatched", "dry_run": False, "response_preview": body.decode("utf-8", errors="ignore")[:200], "feishu_card": feishu_card, "teams_card": teams_card, "email_digest": email_digest}


async def execute_9markets_brand_sweep(
    store: Any, *, markets: list[str] | None = None, keywords: str = "", observations: list[dict[str, Any]] | None = None,
    max_cost_usd: float = 0.0, allow_network: bool = False,
) -> dict[str, Any]:
    if isinstance(max_cost_usd, bool) or not math.isfinite(float(max_cost_usd or 0.0)) or float(max_cost_usd or 0.0) < 0.0:
        raise ValueError("max_cost_usd 必须为 >= 0 的有限数值")
    target_mkts, cap, policy = [normalize_market_code(m) for m in (markets or list(NINE_MARKETS))], float(max_cost_usd or 0.0), hub.get_policy(store)
    kw_list = [k.strip() for k in keywords.replace("\n", ",").split(",") if k.strip()] or ["momcozy"]
    if cap > 0.0 and observations is None:
        if policy.get("max_cost_zero_lock"):
            return {"status": "BLOCKED_MAX_COST_ZERO_LOCK", "cases_created": 0, "skipped_official_count": 0, "markets": target_mkts}
        if monthly_budget_exceeded(store, round(len(target_mkts) * len(kw_list) * 0.00015, 6), float(policy.get("monthly_workspace_cap_usd", 220.0))):
            return {"status": "BLOCKED_MONTHLY_BUDGET_CAP", "blocker": f"月度累计消耗超 ${policy['monthly_workspace_cap_usd']} 硬熔断上限", "spend_month_usd": hub.spend_month_usd(store), "monthly_workspace_cap_usd": policy["monthly_workspace_cap_usd"], "cases_created": 0, "skipped_official_count": 0}
    rows, mode = list(observations or []), ("injected_observations" if observations is not None else "deterministic_9market_drill")
    if observations is None and cap > 0.0:
        for mkt in target_mkts:
            for kw in kw_list[:5]:
                out = await execute_routed_collection(store, "serp_seo_geo", kw, "GB" if mkt == "UK" else mkt, max_cost_usd=cap, serp_result_type="paid")
                if out.get("status") == "BLOCKED_MONTHLY_BUDGET_CAP":
                    return {"status": "BLOCKED_MONTHLY_BUDGET_CAP", "blocker": out.get("blocker", ""), "cases_created": 0, "skipped_official_count": 0}
                paid_rows = [{**r, "market": mkt, "keyword": kw} for r in (out.get("rows") or []) if r.get("serp_item_type") == "paid"]
                rows.extend(paid_rows)
                mode = "live_paid_serp" if paid_rows else mode
    if observations is None and not rows:
        rows = [{"market": target_mkts[0], "keyword": kw_list[0], "display_domain": "www.momcozy.com", "ad_url": "https://momcozy.com/", "headline": "Momcozy Official Store", "verified_payer_name": "Momcozy Official", "verified_payer_country": "香港"}]
        rows.extend([{k: d[k] for k in ("market", "keyword", "ad_slot_type", "display_domain", "ad_url", "headline", "price_text", "verified_payer_name", "verified_payer_country")} for d in _demo_benchmark_cases(current_slot()) if d["market"] in target_mkts])
    created, skipped = [], 0
    for item in rows:
        if normalize_market_code(str(item.get("market") or target_mkts[0])) in target_mkts:
            res = await ingest_ad_observation_to_case(store, item, allow_network=allow_network)
            created.append(res["case"]["case_id"]) if res["case_created"] else None
            skipped += 0 if res["case_created"] else 1
    return {"status": "OK", "mode": mode, "markets": target_mkts, "cases_created": len(created), "created_case_ids": created, "skipped_official_count": skipped, "summary": list_brand_cases(store)}
