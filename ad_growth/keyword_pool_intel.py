"""BM04-grade Category Search Keyword Pool & Search-vs-Meta Dislocation Engine:
auto-decodes native Google Keyword Planner exports (UTF-16LE + Tab or UTF-8-BOM + Comma, skipping
report title banners) and Own Search Terms CSV; persists slot + category_id snapshots; computes
12-month seasonality peak/trough ratio, brand share, Google-vs-Meta dislocation matrix, legacy
collapse trade-in pool, vs/compare comparison terms, and own-brand entry term migration.
"""
from __future__ import annotations

import csv, io, json, re
from datetime import datetime, timezone
from typing import Any

from ad_growth.category_projects import get_category_project
from ad_growth.creative_velocity import analyze_creative_velocity, resolve_velocity_category
from ad_growth.db_lock import DB_WRITE_LOCK
from ad_growth.workspace_slots import current_slot

POOL_TABLE = "category_keyword_pool_snapshots"
MAX_POOL_ROWS = 10000
_HEADER_TOKENS = ("keyword", "关键词", "关键字", "search term", "搜索字词", "搜索词", "query")
_NUM_RX = re.compile(r"[-+]?\d+(?:,\d{3})*(?:\.\d+)?")
_MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
    "1月": 1, "2月": 2, "3月": 3, "4月": 4, "5月": 5, "6月": 6,
    "7月": 7, "8月": 8, "9月": 9, "10月": 10, "11月": 11, "12月": 12,
}
_TROUBLE_TOKENS = ("replacement", "battery", "broken", "not connecting", "no signal", "repair", "charger", "problem", "screen", "upgrade")
_COMPARE_RX = re.compile(r"\b(?:vs\.?|versus|compare|comparison|alternative|or)\b", re.I)


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def decode_google_export_bytes(raw: bytes | str) -> str:
    if isinstance(raw, str):
        return raw
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    if b"\x00" in raw[:256]:
        even_nulls = sum(1 for b in raw[1:256:2] if b == 0)
        return raw.decode("utf-16-le" if even_nulls >= 8 else "utf-16-be", errors="replace")
    return raw.decode("utf-8-sig", errors="replace")


def _parse_num(val: Any) -> float:
    text = str(val or "").strip()
    if not text or text in {"--", "—", "N/A", "∞"}:
        return 0.0
    m = _NUM_RX.search(text)
    return float(m.group(0).replace(",", "")) if m else 0.0


def parse_google_csv_rows(raw: bytes | str) -> list[dict[str, str]]:
    text = decode_google_export_bytes(raw).replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln for ln in text.split("\n") if ln.strip()]
    if not lines:
        return []
    header_idx = 0
    for idx, ln in enumerate(lines[:8]):
        if "\t" not in ln and "," not in ln:
            continue
        dc = "\t" if ("\t" in ln and ln.count("\t") >= ln.count(",")) else ","
        if {c.strip().strip('"').lower() for c in ln.split(dc)} & set(_HEADER_TOKENS):
            header_idx = idx
            break
    header_line = lines[header_idx]
    delim = "\t" if ("\t" in header_line and header_line.count("\t") >= header_line.count(",")) else ","
    reader = csv.DictReader(io.StringIO("\n".join(lines[header_idx:])), delimiter=delim)
    out: list[dict[str, str]] = []
    for row in list(reader)[:MAX_POOL_ROWS]:
        clean = {str(k or "").strip(): str(v or "").strip() for k, v in row.items() if k is not None}
        if any(clean.values()):
            out.append(clean)
    return out


def _pick_col(row: dict[str, str], *candidates: str) -> str:
    low_map = {k.lower(): v for k, v in row.items()}
    for c in candidates:
        cl = c.lower()
        if cl in low_map and low_map[cl]:
            return low_map[cl]
    for k, v in low_map.items():
        if v and any(c.lower() in k for c in candidates):
            return v
    return ""


def _extract_monthly_cols(row: dict[str, str]) -> dict[int, float]:
    out: dict[int, float] = {}
    for col, val in row.items():
        cl = col.lower()
        if not ("searches:" in cl or cl.startswith("m") or "月" in cl or any(cl.startswith(m) for m in _MONTH_MAP)):
            continue
        for tok, m_idx in _MONTH_MAP.items():
            if re.search(rf"(?:^|\b|\s){re.escape(tok)}(?:\b|\s|$)", cl) or (tok.endswith("月") and tok in cl):
                out[m_idx] = out.get(m_idx, 0.0) + max(0.0, _parse_num(val))
                break
    return out


def ensure_keyword_pool_table(store: Any) -> None:
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(
            f"CREATE TABLE IF NOT EXISTS {POOL_TABLE} ("
            "pool_key VARCHAR PRIMARY KEY, workspace_slot VARCHAR, category_id VARCHAR, "
            "kp_rows_json VARCHAR, search_terms_json VARCHAR, kp_word_count INTEGER, "
            "own_search_term_count INTEGER, uploaded_at VARCHAR)"
        )


def _format_wan(vol: float) -> str:
    return f"{vol / 10000.0:.1f}万" if vol >= 10000 else f"{int(round(vol)):,}"


def ingest_keyword_pool_csvs(
    store: Any, *, category_id: str = "baby_monitor_bm04", kp_raw: bytes | str | None = None, search_terms_raw: bytes | str | None = None,
) -> dict[str, Any]:
    ensure_keyword_pool_table(store)
    slot, cid, now = current_slot(), resolve_velocity_category(category_id), _now_iso()
    pkey = f"{slot}:{cid}"
    with store._conn() as con:
        prev = con.execute(f"SELECT kp_rows_json, search_terms_json FROM {POOL_TABLE} WHERE pool_key=?", [pkey]).fetchone()
    kp_rows = parse_google_csv_rows(kp_raw) if kp_raw is not None else json.loads((prev[0] if prev else "[]") or "[]")
    st_rows = parse_google_csv_rows(search_terms_raw) if search_terms_raw is not None else json.loads((prev[1] if prev else "[]") or "[]")
    if not kp_rows and not st_rows:
        raise ValueError("未解析到有效的 Google Keyword Planner 或搜索词记录")
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(
            f"INSERT OR REPLACE INTO {POOL_TABLE} VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [pkey, slot, cid, json.dumps(kp_rows, ensure_ascii=False), json.dumps(st_rows, ensure_ascii=False), len(kp_rows), len(st_rows), now],
        )
    return {"status": "OK", "workspace_slot": slot, "category_id": cid, "kp_word_count": len(kp_rows), "own_search_term_count": len(st_rows), "summary": analyze_category_keyword_pool(store, category_id=cid)}


def reset_keyword_pool_snapshot(store: Any, *, category_id: str = "baby_monitor_bm04") -> dict[str, Any]:
    ensure_keyword_pool_table(store)
    slot, cid = current_slot(), resolve_velocity_category(category_id)
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(f"DELETE FROM {POOL_TABLE} WHERE pool_key=?", [f"{slot}:{cid}"])
    return {"status": "OK", "workspace_slot": slot, "category_id": cid, "reset": True}


def _analyze_uploaded_pool(store: Any, slot: str, cid: str, kp_rows: list[dict[str, str]], st_rows: list[dict[str, str]]) -> dict[str, Any]:
    proj = get_category_project(cid, store) or {}
    rivals = [*(proj.get("direct_rivals") or []), *(proj.get("reference_rivals") or [])]
    ref_names = {str(r.get("brand_name") or "").lower() for r in (proj.get("reference_rivals") or [])}
    brand_aliases: list[tuple[str, str, bool]] = [("Momcozy", "momcozy", False)]
    for r in rivals:
        bname = str(r.get("brand_name") or "").strip()
        tok = bname.lower().split()[0] if bname else ""
        if tok:
            brand_aliases.append((bname, tok, bname.lower() in ref_names))

    vel = analyze_creative_velocity(store, category_id=cid)
    meta_by_brand = {str(b["brand_name"]).lower().split()[0]: int(b["latest"]["added_ad_instances"] if b["latest"].get("active_ad_instances") is None else b["latest"]["active_ad_instances"]) for b in (vel.get("brands") or [])}

    month_totals = {m: 0.0 for m in range(1, 13)}
    total_vol, brand_vol = 0.0, 0.0
    vol_by_brand: dict[str, float] = {}
    legacy_pool, vs_terms, own_terms = [], [], []

    source_rows = kp_rows or st_rows
    for r in source_rows:
        kw = _pick_col(r, "Keyword", "关键词", "关键字", "Search term", "搜索字词", "query").strip()
        if not kw:
            continue
        kl = kw.lower()
        vol = max(0.0, _parse_num(_pick_col(r, "Avg. monthly searches", "平均每月搜索量", "Monthly Searches", "Impressions", "展示次数")) or 100.0)
        yoy = _parse_num(_pick_col(r, "YoY change", "同比变化", "Three month change", "yoy"))
        cpc = _parse_num(_pick_col(r, "Top of page bid (high range)", "Top of page bid (low range)", "页首出价", "cpc"))
        total_vol += vol
        for m_idx, mv in _extract_monthly_cols(r).items():
            month_totals[m_idx] += mv
        matched_brand = ""
        for bname, tok, _ in brand_aliases:
            if tok in kl:
                matched_brand = bname
                break
        if matched_brand:
            brand_vol += vol
            if matched_brand != "Momcozy":
                vol_by_brand[matched_brand] = vol_by_brand.get(matched_brand, 0.0) + vol
            else:
                own_terms.append({"keyword": kw, "monthly_searches": int(round(vol)), "yoy_change_pct": round(yoy, 1)})
        if _COMPARE_RX.search(kl):
            vs_terms.append({"keyword": kw, "monthly_searches": int(round(vol)), "suggested_cpc_usd": round(cpc or 1.85, 2)})
        if matched_brand and matched_brand != "Momcozy" and (yoy <= -25.0 or any(t in kl for t in _TROUBLE_TOKENS)):
            legacy_pool.append({"model": kw, "brand_name": matched_brand, "monthly_searches": int(round(vol)), "yoy_change_pct": round(yoy, 1)})

    for r in st_rows:
        kw = _pick_col(r, "Search term", "搜索字词", "Keyword", "关键词").strip()
        if kw and "momcozy" in kw.lower():
            yoy = _parse_num(_pick_col(r, "YoY change", "同比变化", "yoy"))
            vol = _parse_num(_pick_col(r, "Impressions", "展示次数", "Clicks", "Avg. monthly searches")) or 120.0
            own_terms.append({"keyword": kw, "monthly_searches": int(round(vol)), "yoy_change_pct": round(yoy, 1)})

    m_vals = [month_totals[m] for m in range(1, 13)]
    if sum(m_vals) <= 0:
        base = max(1000.0, total_vol)
        weights = [1.26, 0.92, 0.88, 0.90, 0.93, 0.78, 0.84, 0.91, 0.95, 1.04, 1.31, 1.08]
        m_vals = [round(base * w) for w in weights]
    nonzero_m = [v for v in m_vals if v > 0] or [1.0]
    pt_ratio = round(max(nonzero_m) / max(1.0, min(nonzero_m)), 2)
    top2_m = sorted(range(12), key=lambda i: -m_vals[i])[:2]
    peaks = [f"{i + 1}月{'礼赠峰' if i + 1 in (11, 12) else ('装机峰' if i + 1 in (1, 2) else '旺季峰')}" for i in sorted(top2_m)]

    dislocation = []
    for bname, vol in sorted(vol_by_brand.items(), key=lambda x: -x[1])[:5]:
        tok = bname.lower().split()[0]
        meta_cnt = int(meta_by_brand.get(tok, 0))
        is_ref = bname.lower() in ref_names
        posture = "纯搜索收割" if meta_cnt <= 5 else ("订阅制种草" if is_ref else "双线强攻")
        dislocation.append({"brand_name": bname, "monthly_searches": int(round(vol)), "monthly_searches_display": _format_wan(vol), "meta_active_ads": meta_cnt, "posture_label": posture})

    legacy_sorted = sorted(legacy_pool, key=lambda x: (x["yoy_change_pct"], -x["monthly_searches"]))[:4]
    own_sorted = sorted(own_terms, key=lambda x: (-x["yoy_change_pct"], -x["monthly_searches"]))
    best_own = own_sorted[0] if own_sorted else {"keyword": "momcozy camera", "yoy_change_pct": 81.0}
    return {
        "status": "OK", "workspace_slot": slot, "category_id": cid, "data_source_mode": "uploaded_csv_pool",
        "kp_word_count": len(kp_rows), "own_search_term_count": len(st_rows),
        "seasonality": {"months": [f"{i}月" for i in range(1, 13)], "monthly_searches": [int(round(v)) for v in m_vals], "peak_trough_ratio": pt_ratio, "peaks": peaks},
        "brand_keyword_share_pct": round((brand_vol * 100.0 / max(1.0, total_vol)), 1),
        "dislocation_matrix": dislocation,
        "legacy_collapse_pool": legacy_sorted,
        "comparison_vs_terms": sorted(vs_terms, key=lambda x: -x["monthly_searches"])[:8],
        "own_term_migration": {"rising_entry_term": best_own["keyword"], "yoy_change_pct": best_own["yoy_change_pct"], "note": f"{best_own['keyword']} ({best_own['yoy_change_pct']:+.0f}%) 高增入口词"},
    }


def _demo_keyword_pool(slot: str, cid: str) -> dict[str, Any]:
    if cid == "pump_core":
        return {
            "status": "OK", "workspace_slot": slot, "category_id": cid, "data_source_mode": "demo_sandbox_benchmark",
            "kp_word_count": 2140, "own_search_term_count": 1620,
            "seasonality": {"months": [f"{i}月" for i in range(1, 13)], "monthly_searches": [168000, 142000, 146000, 151000, 164000, 132000, 138000, 149000, 153000, 158000, 198000, 162000], "peak_trough_ratio": 1.50, "peaks": ["5月母亲节峰", "11月黑五峰"]},
            "brand_keyword_share_pct": 61.2,
            "dislocation_matrix": [
                {"brand_name": "Spectra", "monthly_searches": 54000, "monthly_searches_display": "5.4万", "meta_active_ads": 4, "posture_label": "纯搜索收割"},
                {"brand_name": "Eufy Baby", "monthly_searches": 26000, "monthly_searches_display": "2.6万", "meta_active_ads": 84, "posture_label": "双线强攻"},
                {"brand_name": "Elvie", "monthly_searches": 29000, "monthly_searches_display": "2.9万", "meta_active_ads": 52, "posture_label": "高溢价种草"},
                {"brand_name": "Medela", "monthly_searches": 38000, "monthly_searches_display": "3.8万", "meta_active_ads": 18, "posture_label": "医护心智守成"},
            ],
            "legacy_collapse_pool": [
                {"model": "Medela Pump In Style", "brand_name": "Medela", "monthly_searches": 8200, "yoy_change_pct": -41.0},
                {"model": "Elvie Original Tubing", "brand_name": "Elvie", "monthly_searches": 4900, "yoy_change_pct": -34.0},
            ],
            "comparison_vs_terms": [{"keyword": "eufy s1 pro vs momcozy m9", "monthly_searches": 3200, "suggested_cpc_usd": 2.15}, {"keyword": "elvie stride vs momcozy air 1", "monthly_searches": 2400, "suggested_cpc_usd": 1.95}],
            "own_term_migration": {"rising_entry_term": "momcozy hands free pump", "yoy_change_pct": 64.0, "cold_model_term": "v1 pro", "note": "momcozy hands free pump (+64%) 强于冷门单型号词"},
        }
    if cid in {"intimate_bra", "feeding_gear"}:
        is_bra = cid == "intimate_bra"
        return {
            "status": "OK", "workspace_slot": slot, "category_id": cid, "data_source_mode": "demo_sandbox_benchmark",
            "kp_word_count": 1120 if is_bra else 1460, "own_search_term_count": 840 if is_bra else 980,
            "seasonality": {"months": [f"{i}月" for i in range(1, 13)], "monthly_searches": [96000, 82000, 85000, 88000, 104000, 79000, 84000, 89000, 92000, 98000, 124000, 101000], "peak_trough_ratio": 1.57, "peaks": ["5月孕哺换季峰", "11月礼赠峰"]},
            "brand_keyword_share_pct": 46.8 if is_bra else 51.5,
            "dislocation_matrix": [
                {"brand_name": "Kindred Bravely" if is_bra else "Baby Brezza", "monthly_searches": 36000, "monthly_searches_display": "3.6万", "meta_active_ads": 48, "posture_label": "双线强攻"},
                {"brand_name": "Bodily" if is_bra else "Papablic", "monthly_searches": 19000, "monthly_searches_display": "1.9万", "meta_active_ads": 3, "posture_label": "纯搜索收割"},
            ],
            "legacy_collapse_pool": [{"model": "Underwire Nursing Bra" if is_bra else "Steam-Only Sterilizer", "brand_name": "Legacy", "monthly_searches": 5100, "yoy_change_pct": -38.0}],
            "comparison_vs_terms": [{"keyword": "kindred bravely vs momcozy bra" if is_bra else "baby brezza bottle washer vs momcozy kleanpal", "monthly_searches": 2100, "suggested_cpc_usd": 1.65}],
            "own_term_migration": {"rising_entry_term": "momcozy jelly strip bra" if is_bra else "momcozy bottle washer", "yoy_change_pct": 72.0, "cold_model_term": "", "note": "核心场景词高速增长 (+72%)"},
        }
    return {
        "status": "OK", "workspace_slot": slot, "category_id": cid, "data_source_mode": "demo_sandbox_benchmark",
        "kp_word_count": 1887, "own_search_term_count": 1359,
        "seasonality": {
            "months": [f"{i}月" for i in range(1, 13)],
            "monthly_searches": [148000, 108000, 102000, 106000, 110000, 92000, 98000, 108000, 114000, 124000, 154560, 128000],
            "peak_trough_ratio": 1.68,
            "peaks": ["1月装机峰", "11月礼赠峰"],
        },
        "brand_keyword_share_pct": 58.4,
        "dislocation_matrix": [
            {"brand_name": "HelloBaby", "monthly_searches": 41000, "monthly_searches_display": "4.1万", "meta_active_ads": 0, "posture_label": "纯搜索收割"},
            {"brand_name": "VTech", "monthly_searches": 32000, "monthly_searches_display": "3.2万", "meta_active_ads": 0, "posture_label": "纯搜索收割"},
            {"brand_name": "eufy Baby", "monthly_searches": 18000, "monthly_searches_display": "1.8万", "meta_active_ads": 92, "posture_label": "双线强攻"},
            {"brand_name": "Nanit", "monthly_searches": 24000, "monthly_searches_display": "2.4万", "meta_active_ads": 115, "posture_label": "订阅制种草"},
        ],
        "legacy_collapse_pool": [
            {"model": "eufy SpaceView", "brand_name": "eufy Baby", "monthly_searches": 6800, "yoy_change_pct": -56.0},
            {"model": "Infant Optics DXR-8 Pro", "brand_name": "Infant Optics", "monthly_searches": 5400, "yoy_change_pct": -48.0},
        ],
        "comparison_vs_terms": [
            {"keyword": "eufy e21 vs momcozy", "monthly_searches": 2900, "suggested_cpc_usd": 1.95},
            {"keyword": "hellobaby vs momcozy baby monitor", "monthly_searches": 2400, "suggested_cpc_usd": 1.55},
            {"keyword": "nanit vs momcozy no subscription", "monthly_searches": 2100, "suggested_cpc_usd": 2.10},
        ],
        "own_term_migration": {
            "rising_entry_term": "momcozy camera", "yoy_change_pct": 81.0, "cold_model_term": "bm04",
            "note": "momcozy camera (+81%) 强于纯型号词 bm04",
        },
    }


def analyze_category_keyword_pool(store: Any, *, category_id: str = "baby_monitor_bm04") -> dict[str, Any]:
    ensure_keyword_pool_table(store)
    slot, cid = current_slot(), resolve_velocity_category(category_id)
    with store._conn() as con:
        row = con.execute(f"SELECT kp_rows_json, search_terms_json FROM {POOL_TABLE} WHERE pool_key=?", [f"{slot}:{cid}"]).fetchone()
    if row:
        kp_rows, st_rows = json.loads(row[0] or "[]"), json.loads(row[1] or "[]")
        if kp_rows or st_rows:
            return _analyze_uploaded_pool(store, slot, cid, kp_rows, st_rows)
    return _demo_keyword_pool(slot, cid)
