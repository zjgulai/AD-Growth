"""One-shoot multi-cut topology and compliant three-duration counter-pack generation."""
from __future__ import annotations

import re
from typing import Any

from ad_growth.compliance_gate import audit_creative_compliance
from ad_growth.content_factory import SKU_TRUST_FACTS
from ad_growth.runtime_config import runtime_config

_CUT_KEYS = ("cut_6s_bumper", "cut_15s_core", "cut_30s_trust")
_ASPECTS = ("9:16", "1:1", "4:5")


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", str(text or "").lower())


def _shingles(text: str) -> set[str]:
    toks = _tokens(text)
    if len(toks) < 3:
        return set(toks)
    return {" ".join(toks[i:i + 3]) for i in range(len(toks) - 2)}


def _hook_stem(ad: dict[str, Any]) -> str:
    raw = str(ad.get("hook_stem") or ad.get("headline") or ad.get("body_copy") or ad.get("visual_notes") or "")
    toks = _tokens(re.sub(r"\b(v\d+|version\s*\d+|cut|6s|15s|30s)\b", " ", raw.lower()))
    return " ".join(toks[:10])


def _same_shoot(a: dict[str, Any], b: dict[str, Any], threshold: float) -> bool:
    hint_a = str(a.get("shoot_group_hint") or "").strip().lower()
    hint_b = str(b.get("shoot_group_hint") or "").strip().lower()
    if hint_a and hint_b and hint_a == hint_b:
        return True
    stem_a = str(a.get("_stem") or "")
    stem_b = str(b.get("_stem") or "")
    if not stem_a or not stem_b:
        return False
    root_a = " ".join(stem_a.split()[:4])
    root_b = " ".join(stem_b.split()[:4])
    if root_a and root_a == root_b:
        return True
    sa = _shingles(stem_a)
    sb = _shingles(stem_b)
    return bool(sa and sb) and len(sa & sb) / max(1, len(sa | sb)) >= threshold


def _duration_bucket(ad: dict[str, Any]) -> tuple[str, bool]:
    raw = ad.get("duration_sec", ad.get("duration"))
    try:
        duration = float(raw) if raw not in (None, "") else None
    except (TypeError, ValueError):
        duration = None
    if duration is not None:
        if duration <= 8:
            return "cut_6s_bumper", False
        if duration <= 20:
            return "cut_15s_core", False
        return "cut_30s_trust", False
    words = len(_tokens(f"{ad.get('headline', '')} {ad.get('body_copy', '')} {ad.get('visual_notes', '')}"))
    if str(ad.get("media_type", "")).lower() in {"image", "static", "photo"}:
        return "cut_15s_core", True
    if words <= 14:
        return "cut_6s_bumper", True
    if words <= 42:
        return "cut_15s_core", True
    return "cut_30s_trust", True


def _aspect(ad: dict[str, Any]) -> str:
    raw = str(ad.get("aspect_ratio") or ad.get("aspect") or "").lower().replace("x", ":").replace("_", ":").strip()
    compact = raw.replace(" ", "")
    if compact in {"9:16", "vertical", "portrait"}:
        return "9:16"
    if compact in {"1:1", "square"}:
        return "1:1"
    if compact in {"4:5", "feed"}:
        return "4:5"
    return compact if compact in _ASPECTS else ""


def analyze_multi_cut_topology(ads: list[dict[str, Any]]) -> dict[str, Any]:
    """Cluster sibling cuts from the same mother shoot using hook stems and deterministic duration mapping."""
    threshold = float(runtime_config.get_params()["dedup_shingle_threshold"])
    prepared: list[dict[str, Any]] = []
    for idx, ad in enumerate(ads or []):
        item = dict(ad)
        item["_input_index"] = idx
        item["_stem"] = _hook_stem(item)
        prepared.append(item)

    groups: list[list[dict[str, Any]]] = []
    for ad in prepared:
        target = None
        for group in groups:
            if str(group[0].get("brand", "")).lower() == str(ad.get("brand", "")).lower() and any(_same_shoot(ad, peer, threshold) for peer in group):
                target = group
                break
        if target is None:
            groups.append([ad])
        else:
            target.append(ad)

    clusters: list[dict[str, Any]] = []
    total_instances = 0
    for idx, group in enumerate(groups, start=1):
        brand = str(group[0].get("brand") or "unknown")
        duration_matrix = {key: 0 for key in _CUT_KEYS}
        aspect_matrix = {key: 0 for key in _ASPECTS}
        missing_duration = 0
        for ad in group:
            bucket, inferred = _duration_bucket(ad)
            duration_matrix[bucket] += 1
            missing_duration += int(inferred)
            aspect = _aspect(ad)
            if aspect:
                aspect_matrix[aspect] += 1
        instances = len(group)
        total_instances += instances
        clusters.append({
            "cluster_id": f"{re.sub(r'[^a-z0-9]+', '-', brand.lower()).strip('-') or 'unknown'}-ms-{idx:03d}",
            "brand": brand,
            "mother_hook_stem": max((str(x.get("_stem") or "") for x in group), key=len),
            "total_ad_instances": instances,
            "member_ad_ids": [str(x.get("ad_id") or f"ad-{x.get('_input_index', 0) + 1}") for x in group],
            "duration_matrix": duration_matrix,
            "cut_coverage": [key for key in _CUT_KEYS if duration_matrix[key] > 0],
            "aspect_ratio_matrix": aspect_matrix,
            "aspect_coverage": [key for key in _ASPECTS if aspect_matrix[key] > 0],
            "max_days_active": max(int(float(x.get("days_active") or 0)) for x in group),
            "missing_duration_instances": missing_duration,
        })

    unique = len(clusters)
    return {
        "total_ad_instances": total_instances,
        "unique_mother_shoots": unique,
        "unique_shoots": unique,
        "multi_cut_leverage_ratio": round(total_instances / max(unique, 1), 2),
        "dedup_shingle_threshold": threshold,
        "clusters": clusters,
        "mother_shoot_clusters": clusters,
    }


def _word_count(text: str) -> int:
    return len([x for x in str(text or "").split() if any(ch.isalnum() for ch in x)])


def _benefit_count(text: str) -> int:
    terms = ("quiet", "low noise", "portable", "cordless", "comfort", "gentle", "suction", "capacity", "lightweight", "lighter", "cooler", "discreet", "leak", "dry", "easy clean", "fast cleanup", "support", "wireless")
    lowered = str(text or "").lower()
    return sum(1 for term in terms if term in lowered)


def _verified_fact_line(facts: dict[str, Any]) -> str:
    if facts.get("cup_capacity_ml"):
        return f"verified {int(facts['cup_capacity_ml'])}ml cup capacity"
    if facts.get("noise_db_max"):
        return f"verified low-noise design up to {int(facts['noise_db_max'])}dB"
    if facts.get("weight_g"):
        return f"verified {int(facts['weight_g'])}g wearable weight"
    return "verified food-grade BPA-free materials"


def build_one_shoot_three_cuts_pack(
    sku_code: str = "M9",
    market: str = "NA",
    persona_slice: str = "second_time_working",
    pain_cluster: str = "cold_shield_heating",
    competitor: str = "Eufy",
) -> dict[str, Any]:
    """Build one mother-shoot counter package with 6s, 15s and 30s cuts; decision support only."""
    sku = (sku_code or "M9").upper()
    market = (market or "NA").upper()
    if market not in {"NA", "EU"}:
        raise ValueError("market must be NA or EU")
    facts = SKU_TRUST_FACTS.get(sku, SKU_TRUST_FACTS["M9"])
    product = facts["short_name"]
    fact_line = _verified_fact_line(facts)
    trust_anchor = (
        "FDA-registered/cleared breast-pump context, IBCLC-informed education, and FSA/HSA eligibility where applicable."
        if market == "NA"
        else "CE/MDR positioning, LFGB/BPA-free food-contact materials, and transparent VAT-inclusive pricing."
    )
    pain_copy = {
        "cold_shield_heating": "heat buildup and bulky all-day wear",
        "bend_over_leakage": "leak anxiety when bending or lifting",
        "parts_cleaning_nightmare": "late-night washing and reassembly friction",
        "price_warranty_friction": "unclear price and warranty anxiety",
        "suction_drop_or_motor_fail": "suction drop and slow emptying anxiety",
        "noise_office_awkward": "motor noise awkwardness in office routines",
    }.get(pain_cluster.lower(), str(pain_cluster or "daily pumping friction").replace("_", " "))

    hooks = {
        "cut_6s_bumper": "Heat and bulk end here. Cooler, lighter pumping.",
        "cut_15s_core": "Bend, lift, and stay dry through real routines.",
        "cut_30s_trust": "Quiet confidence through verified design.",
    }
    cuts = [
        {
            "cut_id": "CUT_A_6S_BUMPER",
            "duration_sec": 6,
            "placements": ["9:16", "1:1"],
            "hook_en": hooks["cut_6s_bumper"],
            "timeline": [
                {"range": "0-2s", "visual": "Split-screen heat/bulk contrast; no competitor logo or trademark."},
                {"range": "2-6s", "visual": f"Single hard proof card: {fact_line}; end with product silhouette."},
            ],
            "voiceover_en": f"{hooks['cut_6s_bumper']} {product} keeps the proof simple.",
            "cta_en": "See the verified fit.",
        },
        {
            "cut_id": "CUT_B_15S_CORE",
            "duration_sec": 15,
            "placements": ["9:16", "4:5"],
            "hook_en": hooks["cut_15s_core"],
            "timeline": [
                {"range": "0-3s", "visual": "Creator bends to lift a diaper bag, then pauses in relief."},
                {"range": "3-10s", "visual": f"Trademark-free category pain contrast: {pain_copy}, followed by calm product use."},
                {"range": "10-15s", "visual": "CTA card with transparent fit and warranty reminder."},
            ],
            "voiceover_en": f"{hooks['cut_15s_core']} Designed for {persona_slice.replace('_', ' ')} without shame or hype.",
            "cta_en": "Check fit and coverage.",
        },
        {
            "cut_id": "CUT_C_30S_TRUST",
            "duration_sec": 30,
            "placements": ["4:5", "retargeting"],
            "hook_en": hooks["cut_30s_trust"],
            "timeline": [
                {"range": "0-3s", "visual": "Quiet close-up of controlled pumping rhythm; no infant exposure."},
                {"range": "3-18s", "visual": f"Explain {fact_line} and the daily routine problem in plain language."},
                {"range": "18-30s", "visual": f"Trust anchor card: {trust_anchor}"},
            ],
            "voiceover_en": f"{hooks['cut_30s_trust']} {product} uses verified facts, transparent terms, and a calm feeding routine.",
            "cta_en": "Review verified details.",
        },
    ]

    for cut in cuts:
        audit_text = "\n".join([cut["hook_en"], cut["voiceover_en"], cut["cta_en"], trust_anchor])
        cut["hook_word_count"] = _word_count(cut["hook_en"])
        cut["benefit_point_count"] = _benefit_count(cut["hook_en"])
        audit = audit_creative_compliance(
            audit_text,
            market=market,
            sku_code=sku,
            asset_type="paid_ad_script",
            visual_notes="; ".join(x["visual"] for x in cut["timeline"]),
        )
        cut["compliance_audit"] = {
            "verdict": audit["verdict"],
            "can_stage_to_kb": audit["can_stage_to_kb"],
            "blocking_gates": audit["blocking_gates"],
            "revise_gates": audit["revise_gates"],
            "escalate_gates": audit["escalate_gates"],
            "gate_statuses": {gid: gate["status"] for gid, gate in audit["gates"].items()},
            "competitor_trademark_disparagement": audit.get("competitor_trademark_disparagement", {}),
        }

    return {
        "pack_type": "one_shoot_three_cuts_counter_pack",
        "sku_code": sku,
        "market": market,
        "persona_slice": persona_slice,
        "pain_cluster": pain_cluster,
        "competitor_context": competitor,
        "anti_disparagement_rule": "Never name or visually imply the competitor trademark; contrast category pain, not brands.",
        "trust_anchor": trust_anchor,
        "cuts": cuts,
        "production_brief": {
            "single_set_props_and_lighting": {
                "camera_positions": ["9:16 master tripod", "protected-center 1:1 crop frame", "4:5 feed crop frame"],
                "measured_props": ["decibel meter", "150ml measuring cup", "thermal/heat comparison card", "digital scale"],
                "lighting": "soft daylight key with neutral practical background; preserve repeatable blocking for all three durations",
                "no_shoot_red_lines": ["no competitor logo/trademark", "no infant feeding close-up", "no medical diagnosis scene", "no shame or exposed-body framing"],
            },
            "pro_director": [
                "Reserve one mother shoot with repeatable blocking for 6s/15s/30s extraction.",
                "Capture 9:16 master, protected-center 1:1 crop, and 4:5 feed crop in the same setup.",
                "Use product-in-use proof and comparison-table category pain only; never capture competitor marks.",
            ],
            "ecom_performance_lead": [
                "Run Cut A as cold-traffic thumbstop, Cut B as consideration proof, Cut C as trust retargeting.",
                "Keep LP H1 aligned to the winning hook and preserve transparent price/warranty information.",
                "Escalate any medical, infant-on-camera, or trademark copy for human final review before launch.",
            ],
        },
        "hook_constraints": {"max_english_words": 12, "max_benefit_points": 2},
        "all_cuts_compliance_not_blocked": all(cut["compliance_audit"]["verdict"] != "BLOCKED_VETO" for cut in cuts),
        "decision_support_only": True,
        "auto_write_allowed": False,
    }
