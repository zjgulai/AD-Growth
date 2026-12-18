"""2.1.1 Competitor Creative Velocity Engine: workspace-slot & category-isolated snapshot ledger,
dual-caliber period diffs (Ad ID instances vs deduplicated creative fingerprints), tracking-stripped
normalized LP 7-day variant concentration, format/evergreen survival structure, and 3 surge alerts.
"""
from __future__ import annotations

import csv, hashlib, io, re, urllib.parse
from datetime import datetime, timezone
from typing import Any

from ad_growth.category_projects import get_category_project
from ad_growth.db_lock import DB_WRITE_LOCK
from ad_growth.workspace_slots import current_slot

SNAPSHOT_TABLE = "competitor_ad_snapshots"
VALID_CADENCES = {"weekly", "daily_promo"}
VALID_FORMATS = {"video", "image", "carousel"}
MAX_SNAPSHOT_ROWS = 5000
_STRIP_EXACT_PARAMS = frozenset({
    "fbclid", "gclid", "gbraid", "wbraid", "msclkid", "ttclid", "irclickid", "im_ref", "irgwc", "afsrc",
    "wgu", "wgexpiry", "siteid", "_ef_transaction_id", "uid", "oid", "affid", "a_aid", "a_bid", "rs_ref",
    "awc", "sscid", "source", "sv1", "sv_campaign_id", "from_collection", "ref", "aff_id", "rc_ref",
    "foshoref", "cjevent", "ransiteid", "raneaid", "clickref", "click_id", "sub_id", "subid", "subid1", "subid2",
})
_STRIP_PREFIXES = ("utm_", "gad_")
_TOKEN_RX = re.compile(r"[a-z0-9\u4e00-\u9fff]+")
_SLASH_RX = re.compile(r"/{2,}")


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve_velocity_category(category_id: str | None) -> str:
    cid = str(category_id or "").strip().lower()
    return "baby_monitor_bm04" if cid in {"", "all"} else cid


def normalize_cadence(cadence: str | None) -> str:
    val = str(cadence or "weekly").strip().lower()
    if val not in VALID_CADENCES:
        raise ValueError(f"cadence 必须属于: {', '.join(sorted(VALID_CADENCES))}")
    return val


def normalize_landing_page_url(raw_url: str) -> str:
    """Lowercase host (strip www.), strip trailing slash, and remove all marketing/affiliate tracking params."""
    text = str(raw_url or "").strip()
    if not text:
        return ""
    split = urllib.parse.urlsplit(text if "://" in text else f"https://{text}")
    host = (split.hostname or "").lower().strip(".").removeprefix("www.")
    if not host:
        return ""
    port = f":{split.port}" if split.port and split.port not in (80, 443) else ""
    path = _SLASH_RX.sub("/", split.path or "/").rstrip("/")
    kept = sorted(
        (k.strip().lower(), v.strip())
        for k, v in urllib.parse.parse_qsl(split.query, keep_blank_values=False)
        if k.strip().lower() not in _STRIP_EXACT_PARAMS and not any(k.strip().lower().startswith(p) for p in _STRIP_PREFIXES)
    )
    return f"https://{host}{port}{path}{('?' + urllib.parse.urlencode(kept)) if kept else ''}"


def landing_page_path(normalized_url: str) -> str:
    return (urllib.parse.urlsplit(normalized_url).path.rstrip("/") or "/") if normalized_url else "/"


def _media_stem(raw_media: str) -> str:
    text = str(raw_media or "").strip()
    if not text:
        return ""
    if "://" not in text and "/" not in text:
        return " ".join(_TOKEN_RX.findall(text.lower()))
    split = urllib.parse.urlsplit(text if "://" in text else f"https://{text}")
    return f"{(split.hostname or '').lower().removeprefix('www.')}{_SLASH_RX.sub('/', split.path or '').rstrip('/').lower()}"


def compute_creative_fingerprint(row: dict[str, Any]) -> str:
    """Hash canonical visual/media stem + copy stem so reposted duplicate ads never inflate true new creatives."""
    explicit = str(row.get("creative_fingerprint") or "").strip()
    if explicit:
        return explicit[:48]
    brand_key = " ".join(_TOKEN_RX.findall(str(row.get("brand_name") or row.get("brand") or "").lower()))
    media = _media_stem(str(row.get("media_url") or row.get("asset_url") or row.get("video_url") or row.get("image_url") or row.get("visual_key") or ""))
    copy_raw = f"{row.get('headline') or ''} {row.get('copy_text') or row.get('body') or row.get('ad_copy') or ''}"
    copy_stem = " ".join(_TOKEN_RX.findall(copy_raw.lower()))[:240]
    if not media and not copy_stem:
        norm_lp = normalize_landing_page_url(str(row.get("landing_page_url") or row.get("lp_url") or row.get("url") or ""))
        basis = f"{brand_key}|lp:{norm_lp or row.get('ad_id') or ''}|{str(row.get('format_type') or 'video').lower()}"
    else:
        basis = f"{brand_key}|m:{media}|c:{copy_stem}"
    return "cfp_" + hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


def ensure_velocity_table(store: Any) -> None:
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(
            f"CREATE TABLE IF NOT EXISTS {SNAPSHOT_TABLE} ("
            "snapshot_row_id VARCHAR PRIMARY KEY, workspace_slot VARCHAR, category_id VARCHAR, cadence VARCHAR, "
            "period_key VARCHAR, brand_name VARCHAR, is_own_brand BOOLEAN, camp VARCHAR, ad_id VARCHAR, "
            "creative_fingerprint VARCHAR, format_type VARCHAR, active_days INTEGER, raw_landing_url VARCHAR, "
            "normalized_lp VARCHAR, headline VARCHAR, uploaded_at VARCHAR)"
        )


def _brand_camp_lookup(store: Any, category_id: str) -> dict[str, tuple[bool, str]]:
    lookup: dict[str, tuple[bool, str]] = {"momcozy": (True, "own")}
    proj = get_category_project(category_id, store) or {}
    for camp_key in ("direct", "reference"):
        for r in proj.get(f"{camp_key}_rivals") or []:
            lookup[str(r.get("brand_name") or "").strip().lower()] = (False, camp_key)
            lookup[str(r.get("brand_id") or "").strip().lower()] = (False, camp_key)
    return lookup


def ingest_competitor_ad_snapshots(
    store: Any, rows: list[dict[str, Any]], *, category_id: str = "baby_monitor_bm04", cadence: str = "weekly", replace_category: bool = False,
) -> dict[str, Any]:
    if not isinstance(rows, list) or not rows:
        raise ValueError("快照记录不能为空")
    if len(rows) > MAX_SNAPSHOT_ROWS:
        raise ValueError(f"单次上传快照行数不得超过 {MAX_SNAPSHOT_ROWS}")
    ensure_velocity_table(store)
    cid, cad, slot, now = resolve_velocity_category(category_id), normalize_cadence(cadence), current_slot(), _now_iso()
    camp_map = _brand_camp_lookup(store, cid)
    prepared: list[list[Any]] = []
    for idx, r in enumerate(rows):
        period = str(r.get("period_key") or r.get("period") or r.get("week") or r.get("date") or "").strip()
        brand = str(r.get("brand_name") or r.get("brand") or "").strip()
        ad_id = str(r.get("ad_id") or f"AD-{idx + 1}").strip()
        if not period or not brand:
            raise ValueError(f"第 {idx + 1} 行缺少 period_key 或 brand_name")
        bl = brand.lower()
        is_own, default_camp = camp_map.get(bl, ("momcozy" in bl, "own" if "momcozy" in bl else "direct"))
        camp = str(r.get("camp") or default_camp).strip().lower()
        fr = str(r.get("format_type") or r.get("format") or "video").strip().lower()
        fmt = fr if fr in VALID_FORMATS else ("carousel" if ("carousel" in fr or "轮播" in fr) else ("image" if ("image" in fr or "图" in fr) else "video"))
        try:
            days = max(0, int(float(r.get("active_days") if r.get("active_days") is not None else (r.get("days_active") or 7))))
        except (TypeError, ValueError):
            days = 7
        raw_lp = str(r.get("landing_page_url") or r.get("lp_url") or r.get("url") or "").strip()
        norm_lp = normalize_landing_page_url(raw_lp)
        cfp = compute_creative_fingerprint({**r, "brand_name": brand, "format_type": fmt, "landing_page_url": raw_lp, "ad_id": ad_id})
        headline = str(r.get("headline") or r.get("copy_text") or r.get("body") or "").strip()[:180]
        prepared.append([f"{slot}:{cid}:{cad}:{period}:{bl}:{ad_id}", slot, cid, cad, period, brand, bool(is_own), camp, ad_id, cfp, fmt, days, raw_lp, norm_lp, headline, now])
    with DB_WRITE_LOCK, store._conn() as con:
        if replace_category:
            con.execute(f"DELETE FROM {SNAPSHOT_TABLE} WHERE workspace_slot=? AND category_id=? AND cadence=?", [slot, cid, cad])
        con.executemany(f"INSERT OR REPLACE INTO {SNAPSHOT_TABLE} VALUES ({','.join(['?'] * 16)})", prepared)
    return {"status": "OK", "ingested_rows": len(prepared), "workspace_slot": slot, "category_id": cid, "cadence": cad, "summary": analyze_creative_velocity(store, category_id=cid, cadence=cad)}


def ingest_competitor_ad_csv(store: Any, csv_bytes: bytes, *, category_id: str = "baby_monitor_bm04", cadence: str = "weekly") -> dict[str, Any]:
    rows = [dict(r) for r in csv.DictReader(io.StringIO(csv_bytes.decode("utf-8-sig", errors="replace"))) if any(str(v or "").strip() for v in r.values())]
    return ingest_competitor_ad_snapshots(store, rows, category_id=category_id, cadence=cadence)


def _fetch_rows(store: Any, slot: str, cid: str, cad: str) -> list[dict[str, Any]]:
    ensure_velocity_table(store)
    cols = ("snapshot_row_id", "workspace_slot", "category_id", "cadence", "period_key", "brand_name", "is_own_brand", "camp", "ad_id", "creative_fingerprint", "format_type", "active_days", "raw_landing_url", "normalized_lp", "headline", "uploaded_at")
    with store._conn() as con:
        raw = con.execute(f"SELECT * FROM {SNAPSHOT_TABLE} WHERE workspace_slot=? AND category_id=? AND cadence=? ORDER BY period_key ASC, brand_name ASC, ad_id ASC", [slot, cid, cad]).fetchall()
    return [dict(zip(cols, r)) for r in raw]


def _analyze_persisted_rows(rows: list[dict[str, Any]], *, slot: str, cid: str, cad: str) -> dict[str, Any]:
    all_periods = sorted({r["period_key"] for r in rows})
    periods = all_periods[-8:]
    brands = sorted({r["brand_name"] for r in rows}, key=lambda b: (0 if "momcozy" in b.lower() else 1, b.lower()))
    by_bp: dict[tuple[str, str], list[dict[str, Any]]] = {}
    brand_meta: dict[str, tuple[bool, str]] = {}
    for r in rows:
        by_bp.setdefault((r["brand_name"], r["period_key"]), []).append(r)
        brand_meta[r["brand_name"]] = (bool(r["is_own_brand"]), str(r["camp"] or "direct"))

    series_by_brand: dict[str, list[dict[str, Any]]] = {}
    for brand in brands:
        seen_cfp, prev_ids, pts = set(), set(), []
        for idx, p in enumerate(all_periods):
            cur_rows = by_bp.get((brand, p), [])
            cur_ids, cur_cfps = {r["ad_id"] for r in cur_rows}, {r["creative_fingerprint"] for r in cur_rows}
            if idx == 0:
                fresh = [r for r in cur_rows if int(r["active_days"]) <= 14] or cur_rows
                added_inst, removed_inst, added_uniq = len({r["ad_id"] for r in fresh}), 0, len({r["creative_fingerprint"] for r in fresh})
            else:
                added_inst, removed_inst, added_uniq = len(cur_ids - prev_ids), len(prev_ids - cur_ids), len(cur_cfps - seen_cfp)
            seen_cfp.update(cur_cfps)
            prev_ids = cur_ids
            pts.append({"period_key": p, "active_ad_instances": len(cur_ids), "active_unique_creatives": len(cur_cfps), "added_ad_instances": added_inst, "added_unique_creatives": added_uniq, "removed_ad_instances": removed_inst, "net_delta": added_inst - removed_inst})
        series_by_brand[brand] = [pt for pt in pts if pt["period_key"] in set(periods)]

    latest_p = all_periods[-1]
    prior_lps = {r["normalized_lp"] for r in rows if r["period_key"] != latest_p and r["normalized_lp"]} if len(all_periods) > 1 else set()
    latest_rows = [r for r in rows if r["period_key"] == latest_p]
    prev_ids_map: dict[str, set[str]] = {}
    if len(all_periods) >= 2:
        for r in rows:
            if r["period_key"] == all_periods[-2]:
                prev_ids_map.setdefault(r["brand_name"], set()).add(r["ad_id"])

    lp_buckets: dict[tuple[str, str], dict[str, Any]] = {}
    for r in latest_rows:
        nlp = r["normalized_lp"]
        if not nlp:
            continue
        is_recent = (r["ad_id"] not in prev_ids_map.get(r["brand_name"], set())) if len(all_periods) >= 2 else (int(r["active_days"]) <= 7)
        b = lp_buckets.setdefault((r["brand_name"], nlp), {"brand_name": r["brand_name"], "is_own_brand": bool(r["is_own_brand"]), "normalized_lp": nlp, "lp_path": landing_page_path(nlp), "v7": set(), "c7": set(), "tot": set(), "sample_headline": r["headline"], "first_seen": (len(all_periods) > 1 and nlp not in prior_lps and landing_page_path(nlp) != "/")})
        b["tot"].add(r["ad_id"])
        if is_recent or int(r["active_days"]) <= 7:
            b["v7"].add(r["ad_id"])
            b["c7"].add(r["creative_fingerprint"])

    lp_concentration = sorted([
        {"brand_name": v["brand_name"], "is_own_brand": v["is_own_brand"], "normalized_lp": v["normalized_lp"], "lp_path": v["lp_path"], "variant_count_7d": len(v["v7"]), "unique_creative_count_7d": len(v["c7"]), "total_active_ads": len(v["tot"]), "first_seen_in_latest": v["first_seen"], "sample_headline": v["sample_headline"]}
        for v in lp_buckets.values()
    ], key=lambda x: (-x["variant_count_7d"], -x["total_active_ads"], x["normalized_lp"]))

    tot_n = max(1, len(latest_rows))
    vid_pct = round(sum(1 for r in latest_rows if r["format_type"] == "video") * 100.0 / tot_n, 1)
    img_pct = round(sum(1 for r in latest_rows if r["format_type"] == "image") * 100.0 / tot_n, 1)
    car_pct = round(max(0.0, 100.0 - vid_pct - img_pct), 1)
    early_rows = [r for r in rows if r["period_key"] == all_periods[0]]
    early_vid = (sum(1 for r in early_rows if r["format_type"] == "video") * 100.0 / max(1, len(early_rows))) if early_rows else vid_pct
    evergreen_pct = round(sum(1 for r in latest_rows if int(r["active_days"]) >= 45) * 100.0 / tot_n, 1)

    alerts: list[dict[str, Any]] = []
    own_brand = next((b for b, (own, _) in brand_meta.items() if own), "")
    own_pts = series_by_brand.get(own_brand, [])
    for brand in brands:
        is_own, camp = brand_meta[brand]
        if is_own:
            continue
        pts = series_by_brand[brand]
        if len(pts) >= 2 and pts[-2]["added_unique_creatives"] > 0:
            prev_u, cur_u = pts[-2]["added_unique_creatives"], pts[-1]["added_unique_creatives"]
            growth_pct = round((cur_u - prev_u) * 100.0 / prev_u, 1)
            if growth_pct > 50.0:
                alerts.append({"alert_type": "SURGE_OVER_50PCT", "severity": "P0", "brand_name": brand, "wow_unique_growth_pct": growth_pct, "added_unique_creatives": cur_u, "added_ad_instances": pts[-1]["added_ad_instances"], "title": f"{brand} 本期真新片环比 +{growth_pct:.0f}%（{cur_u} 真新片 / {pts[-1]['added_ad_instances']} 实例）"})
        if camp == "direct" and len(pts) >= 2 and len(own_pts) >= 2:
            o1, o2, c1, c2 = own_pts[-2]["active_ad_instances"], own_pts[-1]["active_ad_instances"], pts[-2]["active_ad_instances"], pts[-1]["active_ad_instances"]
            if o1 > 0 and o2 > 0 and c1 >= 3.0 * o1 and c2 >= 3.0 * o2:
                ratio = round(c2 / o2, 2)
                alerts.append({"alert_type": "CAPACITY_GAP_3X", "severity": "P1", "brand_name": brand, "capacity_ratio": ratio, "title": f"{brand} 在投活跃总量连续 2 期达自家 {ratio}x（{c2} vs {o2}）"})
    for lpi in lp_concentration:
        if not lpi["is_own_brand"] and lpi["variant_count_7d"] >= 20:
            alerts.append({"alert_type": "LP_VARIANT_BLITZ_20", "severity": "P0", "brand_name": lpi["brand_name"], "normalized_lp": lpi["normalized_lp"], "lp_path": lpi["lp_path"], "variant_count_7d": lpi["variant_count_7d"], "title": f"单页 {lpi['lp_path']} 7 日内集中上新 {lpi['variant_count_7d']} 条变体"})

    top_comp = next((b for b in brands if not brand_meta[b][0]), brands[0])
    top_pt = series_by_brand[top_comp][-1]
    return {
        "status": "OK", "workspace_slot": slot, "category_id": cid, "cadence": cad, "data_source_mode": "persisted_snapshots",
        "periods": periods,
        "brands": [{"brand_name": b, "is_own_brand": brand_meta[b][0], "camp": brand_meta[b][1], "latest": series_by_brand[b][-1], "series": series_by_brand[b]} for b in brands],
        "format_structure": {"video_pct": vid_pct, "video_delta_pct": round(vid_pct - early_vid, 1), "image_pct": img_pct, "carousel_pct": car_pct, "evergreen_45d_pct": evergreen_pct},
        "lp_concentration": lp_concentration[:12], "first_seen_lps": [x for x in lp_concentration if x["first_seen_in_latest"] and not x["is_own_brand"]], "alerts": alerts,
        "kpis": {"lead_rival_brand": top_comp, "lead_added_unique": top_pt["added_unique_creatives"], "lead_added_instances": top_pt["added_ad_instances"], "lead_net_delta": top_pt["net_delta"], "top_lp_variants_7d": lp_concentration[0]["variant_count_7d"] if lp_concentration else 0, "top_lp_path": lp_concentration[0]["lp_path"] if lp_concentration else "—", "evergreen_45d_pct": evergreen_pct, "alert_count": len(alerts)},
    }


def _demo_velocity_benchmark(slot: str, cid: str, cad: str) -> dict[str, Any]:
    periods = [f"12-{11 + i:02d}" for i in range(8)] if cad == "daily_promo" else [f"W{44 + i}" for i in range(8)]
    if cid == "pump_core":
        lead, own, peer, lp_url, variants = "Eufy Baby", "Momcozy", "Elvie / Medela", "https://eufy.com/products/eufy-s1-pro", 22
        u_vals, i_vals, m_vals, p_vals = [12, 13, 15, 16, 17, 20, 22, 35], [22, 24, 28, 30, 34, 41, 56, 84], [18, 19, 21, 20, 22, 24, 25, 27], [11, 12, 13, 12, 11, 13, 14, 15]
        fmt = {"video_pct": 66.0, "video_delta_pct": 12.0, "image_pct": 22.0, "carousel_pct": 12.0, "evergreen_45d_pct": 21.6}
    else:
        lead, own, peer, lp_url, variants = "eufy Baby", "Momcozy", "Nanit / VTech / HelloBaby", "https://eufy.com/products/eufy-e21", 24
        u_vals, i_vals, m_vals, p_vals = [11, 13, 14, 16, 18, 20, 25, 41], [20, 24, 28, 31, 36, 40, 62, 92], [17, 19, 21, 20, 23, 24, 25, 27], [13, 14, 16, 15, 14, 16, 17, 18]
        fmt = {"video_pct": 62.0, "video_delta_pct": 14.0, "image_pct": 26.0, "carousel_pct": 12.0, "evergreen_45d_pct": 18.4}

    def _mk(u_arr: list[int], i_arr: list[int], base_active: int) -> list[dict[str, Any]]:
        out, act = [], base_active
        for idx, p in enumerate(periods):
            rem = max(3, int(round(i_arr[idx] * 0.35))) if idx > 0 else 4
            net = i_arr[idx] - rem
            act = max(i_arr[idx], act + net)
            out.append({"period_key": p, "active_ad_instances": act, "active_unique_creatives": max(u_arr[idx], int(round(act * 0.58))), "added_ad_instances": i_arr[idx], "added_unique_creatives": u_arr[idx], "removed_ad_instances": rem, "net_delta": net})
        return out

    s_lead, s_own, s_peer = _mk(u_vals, i_vals, 54), _mk(m_vals, [x + 8 for x in m_vals], 46), _mk(p_vals, [x + 6 for x in p_vals], 34)
    wow_pct, lp_path = round((u_vals[-1] - u_vals[-2]) * 100.0 / u_vals[-2], 1), landing_page_path(lp_url)
    lp_item = {"brand_name": lead, "is_own_brand": False, "normalized_lp": lp_url, "lp_path": lp_path, "variant_count_7d": variants, "unique_creative_count_7d": 16, "total_active_ads": variants + 8, "first_seen_in_latest": True, "sample_headline": f"{lead} Flagship Launch"}
    alerts = [
        {"alert_type": "SURGE_OVER_50PCT", "severity": "P0", "brand_name": lead, "wow_unique_growth_pct": wow_pct, "added_unique_creatives": u_vals[-1], "added_ad_instances": i_vals[-1], "title": f"异动：{lead.split()[0]} 本周真新片环比 +{wow_pct:.0f}%，单页 {lp_path} 集中上新 {variants} 条"},
        {"alert_type": "LP_VARIANT_BLITZ_20", "severity": "P0", "brand_name": lead, "normalized_lp": lp_url, "lp_path": lp_path, "variant_count_7d": variants, "title": f"单页 {lp_path} 7 日内集中上新 {variants} 条变体"},
    ]
    return {
        "status": "OK", "workspace_slot": slot, "category_id": cid, "cadence": cad, "data_source_mode": "demo_sandbox_benchmark", "periods": periods,
        "brands": [{"brand_name": lead, "is_own_brand": False, "camp": "direct", "latest": s_lead[-1], "series": s_lead}, {"brand_name": own, "is_own_brand": True, "camp": "own", "latest": s_own[-1], "series": s_own}, {"brand_name": peer, "is_own_brand": False, "camp": "reference", "latest": s_peer[-1], "series": s_peer}],
        "format_structure": fmt, "lp_concentration": [lp_item], "first_seen_lps": [lp_item], "alerts": alerts,
        "kpis": {"lead_rival_brand": lead, "lead_added_unique": s_lead[-1]["added_unique_creatives"], "lead_added_instances": s_lead[-1]["added_ad_instances"], "lead_net_delta": s_lead[-1]["net_delta"], "top_lp_variants_7d": variants, "top_lp_path": lp_path, "evergreen_45d_pct": fmt["evergreen_45d_pct"], "alert_count": len(alerts)},
    }


def analyze_creative_velocity(store: Any, *, category_id: str = "baby_monitor_bm04", cadence: str = "weekly") -> dict[str, Any]:
    slot, cid, cad = current_slot(), resolve_velocity_category(category_id), normalize_cadence(cadence)
    rows = _fetch_rows(store, slot, cid, cad)
    return _analyze_persisted_rows(rows, slot=slot, cid=cid, cad=cad) if rows else _demo_velocity_benchmark(slot, cid, cad)
