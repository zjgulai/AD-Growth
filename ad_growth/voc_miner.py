"""Competitor 1-2 star review miner with PII redaction and SKU-routed counter packs."""
from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter, defaultdict
from typing import Any

from ad_growth.content_factory import generate_amazon_listing_persuasion_chain
from ad_growth.economics import evaluate_sku_economics_gate
from ad_growth.multi_cut_topology import build_one_shoot_three_cuts_pack
from ad_growth.runtime_config import runtime_config

MAX_VOC_CSV_BYTES = 10 * 1024 * 1024

_FAILURE_CLUSTER_MAP: dict[str, dict[str, Any]] = {
    "HEATING_OR_WEIGHT_BURDEN": {
        "primary_sku": "M9",
        "fallback_sku": "M5",
        "pain_cluster": "cold_shield_heating",
        "keywords": ("heat", "hot", "warm", "sweat", "heavy", "bulk", "weight", "uncomfortable", "发热", "闷热", "烫", "重", "笨重"),
    },
    "BEND_OVER_LEAKAGE": {
        "primary_sku": "AIR_1",
        "fallback_sku": "M5",
        "pain_cluster": "bend_over_leakage",
        "keywords": ("leak", "leaking", "spill", "spilled", "bend", "bend over", "milk everywhere", "漏奶", "漏", "洒", "弯腰"),
    },
    "PARTS_CLEANING_NIGHTMARE": {
        "primary_sku": "M5",
        "fallback_sku": "S12_PRO",
        "pain_cluster": "parts_cleaning_nightmare",
        "keywords": ("parts", "wash", "washing", "clean", "cleaning", "scrub", "assemble", "assembly", " dishwasher", "零件", "清洗", "难洗", "组装"),
    },
    "SUCTION_DROP_OR_MOTOR_FAIL": {
        "primary_sku": "V2",
        "fallback_sku": "M9",
        "pain_cluster": "suction_drop_or_motor_fail",
        "keywords": ("suction drop", "weak suction", "lost suction", "motor", "empty slowly", "slow emptying", "not emptying", "吸力", "排空慢", "马达", "故障"),
    },
    "NOISE_OFFICE_AWKWARD": {
        "primary_sku": "AIR_1",
        "fallback_sku": "M5",
        "pain_cluster": "noise_office_awkward",
        "keywords": ("noise", "noisy", "loud", "office", "zoom", "embarrass", "awkward", "吵", "噪音", "职场", "会议", "尴尬"),
    },
    "PRICE_WARRANTY_FRICTION": {
        "primary_sku": "S12_PRO",
        "fallback_sku": "M5",
        "pain_cluster": "price_warranty_friction",
        "keywords": ("price", "expensive", "overpriced", "warranty", "return", "refund", "cost", "value", "售后", "保修", "价格", "贵", "退货"),
    },
}
_NEGATIVE_HINTS = ("terrible", "worst", "hate", "disappointed", "broken", "leak", "pain", "bad", "awful", "refund", "差", "失望", "糟糕", "太贵", "推诿", "崩溃", "麻烦", "漏", "坏", "退")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?\d[\d\s().-]{7,17}\d)(?!\d)")
_HANDLE_RE = re.compile(r"(?<![\w.])@[A-Za-z0-9_][A-Za-z0-9_.-]*")
_HEADER_ALIASES = {
    "review_id": ("review_id", "reviewid", "id", "评论id", "评论编号"),
    "competitor": ("competitor", "brand", "竞品品牌", "品牌"),
    "product_name": ("product_name", "product", "model", "竞品型号", "型号"),
    "source": ("source", "platform", "来源"),
    "rating": ("rating", "stars", "星级", "评分"),
    "review_date": ("review_date", "date", "日期", "评论日期"),
    "title": ("title", "标题"),
    "body": ("body", "review", "content", "评论内容", "内容", "正文"),
    "verified_purchase": ("verified_purchase", "verified", "已验证购买"),
    "market": ("market", "市场"),
}


def _decode(raw: bytes | str) -> str:
    if isinstance(raw, bytes):
        if len(raw) > MAX_VOC_CSV_BYTES:
            raise ValueError("VoC CSV exceeds 10MB security cap")
        return raw.decode("utf-8-sig", errors="replace")
    text = str(raw or "")
    if len(text.encode("utf-8")) > MAX_VOC_CSV_BYTES:
        raise ValueError("VoC CSV exceeds 10MB security cap")
    return text.lstrip("\ufeff")


def _canonical_row(row: dict[str, Any]) -> dict[str, str]:
    lowered = {str(k or "").strip().lower(): str(v or "").strip() for k, v in row.items()}
    out: dict[str, str] = {}
    for canonical, aliases in _HEADER_ALIASES.items():
        out[canonical] = next((lowered[a] for a in aliases if a in lowered and lowered[a] != ""), "")
    return out


def _truthy(value: str) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "是", "已验证"}


def _phone_digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def _redact_pii(text: str) -> tuple[str, int]:
    count = 0
    def sub(pattern: re.Pattern[str], repl: str, value: str) -> str:
        nonlocal count
        value, n = pattern.subn(repl, value)
        count += n
        return value
    def phone_sub(value: str) -> str:
        def repl(match: re.Match[str]) -> str:
            nonlocal count
            if len(_phone_digits(match.group(0))) < 10:
                return match.group(0)
            count += 1
            return "[redacted-phone]"
        return _PHONE_RE.sub(repl, value)
    text = sub(_EMAIL_RE, "[redacted-email]", text)
    text = sub(_HANDLE_RE, "[redacted-handle]", text)
    text = phone_sub(text)
    return re.sub(r"\s+", " ", text).strip(), count


def _quote_20w(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", cleaned))
    if chinese_chars >= max(2, len(cleaned) // 4):
        return cleaned[:35] + ("…" if len(cleaned) > 35 else "")
    words = cleaned.split()
    return " ".join(words[:20]) + ("…" if len(words) > 20 else "")


def _rating(row: dict[str, str]) -> float | None:
    try:
        return float(str(row.get("rating", "")).replace("星", "").strip())
    except (TypeError, ValueError):
        return None


def _market(value: str) -> str:
    raw = str(value or "").strip().upper()
    if raw in {"NA", "US", "USA", "CA", "CANADA", "NORTH_AMERICA", "北美", "美国", "加拿大"}:
        return "NA"
    if raw in {"EU", "UK", "GB", "DE", "FR", "IT", "ES", "NL", "GERMANY", "欧洲", "欧盟", "德国"}:
        return "EU"
    return "NA"


def _is_negative(row: dict[str, str]) -> bool:
    rating = _rating(row)
    if rating is not None and rating <= 2.0:
        return True
    blob = f"{row.get('title', '')} {row.get('body', '')}".lower()
    return any(term in blob for term in _NEGATIVE_HINTS)


def _cluster(row: dict[str, str]) -> str:
    blob = f"{row.get('title', '')} {row.get('body', '')}".lower()
    scores = {
        key: sum(1 for term in spec["keywords"] if term in blob)
        for key, spec in _FAILURE_CLUSTER_MAP.items()
    }
    best, score = max(scores.items(), key=lambda kv: kv[1])
    return best if score else "UNMAPPED_NEGATIVE_FRICTION"


def _sku_gate(sku: str, channel: str = "shopify_dtc") -> dict[str, Any]:
    try:
        return evaluate_sku_economics_gate(sku, channel=channel)
    except Exception as exc:
        return {"gate_passed": False, "error": str(exc), "inventory_locked": True, "margin_locked": True, "sku": {"inventory_rate_pct": 0.0}}


def _select_sku(spec: dict[str, Any], channel: str = "shopify_dtc") -> dict[str, Any]:
    primary = spec["primary_sku"]
    fallback = spec["fallback_sku"]
    primary_gate = _sku_gate(primary, channel)
    primary_inventory = float(primary_gate.get("sku", {}).get("inventory_rate_pct", 0.0) or 0.0)
    use_fallback = (not primary_gate.get("gate_passed")) or primary_inventory < 90.0
    selected = fallback if use_fallback else primary
    selected_gate = _sku_gate(selected, channel) if use_fallback else primary_gate
    reroute_reason = ""
    if use_fallback:
        reasons = primary_gate.get("block_reasons") or []
        reroute_reason = reasons[0] if reasons else f"{primary} inventory/margin gate failed; rerouted to {fallback}"
    return {
        "primary_sku": primary,
        "fallback_sku": fallback,
        "selected_sku": selected,
        "inventory_rerouted": bool(use_fallback),
        "inventory_reroute_reason": reroute_reason,
        "primary_inventory_rate_pct": primary_inventory,
        "selected_inventory_rate_pct": float(selected_gate.get("sku", {}).get("inventory_rate_pct", 0.0) or 0.0),
        "economics_gate": {
            "gate_passed": bool(selected_gate.get("gate_passed")),
            "inventory_locked": bool(selected_gate.get("inventory_locked")),
            "margin_locked": bool(selected_gate.get("margin_locked")),
            "block_reasons": selected_gate.get("block_reasons", []),
        },
    }


def parse_competitor_reviews_rows(rows: list[dict[str, Any]], channel: str = "shopify_dtc") -> dict[str, Any]:
    """Rows-oriented public entry point (v4.6 data-hub adapter contract).

    Accepts canonical-shaped dict rows (competitor/product_name/source/rating/title/body/market/...)
    and reuses 100% of the CSV pipeline downstream: PII redaction, negative filter, 6 failure
    clusters, SKU inventory rerouting, counter-pack generation and the PII leak self-check.
    """
    buf = io.StringIO()
    fieldnames = ["review_id", "competitor", "product_name", "source", "rating", "review_date", "title", "body", "verified_purchase", "market"]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: str(row.get(k) or "") for k in fieldnames})
    return parse_competitor_reviews_csv(buf.getvalue(), filename="social_voc_rows.csv", channel=channel)


def parse_competitor_reviews_csv(raw_bytes_or_text: bytes | str, filename: str = "reviews.csv", channel: str = "shopify_dtc") -> dict[str, Any]:
    """Parse bilingual competitor review CSV, retain only negative evidence, redact PII and build counter packs."""
    text = _decode(raw_bytes_or_text)
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("VoC CSV header row is required")

    reviews: list[dict[str, Any]] = []
    total_rows = 0
    pii_redactions = 0
    for idx, raw_row in enumerate(reader, start=1):
        total_rows += 1
        row = _canonical_row(raw_row)
        if not row.get("body") or not _is_negative(row):
            continue
        sanitized_title, n1 = _redact_pii(row.get("title", ""))
        sanitized_body, n2 = _redact_pii(row.get("body", ""))
        redaction_count = n1 + n2
        pii_redactions += redaction_count
        rating = _rating(row)
        reviews.append({
            "review_id": row.get("review_id") or f"voc-{idx}",
            "competitor": row.get("competitor") or "unknown",
            "product_name": row.get("product_name") or "unknown",
            "source": (row.get("source") or "amazon").lower(),
            "rating": rating,
            "review_date": row.get("review_date"),
            "title": sanitized_title,
            "body": sanitized_body,
            "verified_purchase": _truthy(row.get("verified_purchase", "")),
            "market": _market(row.get("market", "")),
            "failure_cluster": _cluster(row),
            "verbatim_quote_20w": _quote_20w(f"{sanitized_title}. {sanitized_body}"),
            "pii_redacted": redaction_count > 0,
            "pii_redaction_count": redaction_count,
        })

    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for review in reviews:
        grouped[(review["failure_cluster"], review["market"], review["competitor"])].append(review)

    counter_packs: list[dict[str, Any]] = []
    for (cluster, market, competitor), rows in sorted(grouped.items(), key=lambda item: (-len(item[1]), item[0])):
        spec = _FAILURE_CLUSTER_MAP.get(cluster, {
            "primary_sku": "M9",
            "fallback_sku": "M5",
            "pain_cluster": "cold_shield_heating",
        })
        sku_route = _select_sku(spec, channel)
        pack = build_one_shoot_three_cuts_pack(
            sku_code=sku_route["selected_sku"],
            market=market,
            persona_slice="second_time_working",
            pain_cluster=spec["pain_cluster"],
            competitor=competitor,
        )
        full_amazon_listing = generate_amazon_listing_persuasion_chain(
            sku_code=sku_route["selected_sku"],
            market=market,
            persona_slice="second_time_working",
        )
        amazon_listing = {
            "sku_code": full_amazon_listing.get("sku_code"),
            "market": full_amazon_listing.get("market"),
            "persona_slice": full_amazon_listing.get("persona_slice"),
            "persuasion_chain_6_8s": full_amazon_listing.get("persuasion_chain_6_8s"),
            "bullets_5_slot": full_amazon_listing.get("bullets_5_slot"),
            "title_3_segment": full_amazon_listing.get("title_3_segment"),
            "compliance_verdict": full_amazon_listing.get("compliance_verdict"),
        }
        counter_packs.append({
            "failure_cluster": cluster,
            "market": market,
            "decision_support_only": True,
            "auto_write_allowed": False,
            "competitor": competitor,
            "review_count": len(rows),
            "verbatim_evidence": [row["verbatim_quote_20w"] for row in rows[:3]],
            **sku_route,
            "one_shoot_three_cuts_pack": pack,
            "amazon_listing_persuasion": amazon_listing,
            "compliance": {
                "all_cuts_not_blocked": pack["all_cuts_compliance_not_blocked"],
                "cut_verdicts": {cut["cut_id"]: cut["compliance_audit"]["verdict"] for cut in pack["cuts"]},
                "anti_trademark_disparagement": True,
            },
            "recommended_testing_slot": {
                "slot_id": f"T20-VOC-{len(counter_packs) + 1:02d}",
                "pool": "TEST_20_PERCENT",
                "reason": "competitor VoC objection requires isolated one-variable testing; do not blend into Scaling winners.",
            },
            "amazon_objection_neutralizers": {
                "step3_4_6s_proof_trust": amazon_listing.get("persuasion_chain_6_8s", {}).get("step3_4_6s_proof_trust"),
                "step4_6_8s_close_cta": amazon_listing.get("persuasion_chain_6_8s", {}).get("step4_6_8s_close_cta"),
            },
            "counter_delivery_sheet": {
                "sku_code": sku_route["selected_sku"],
                "market": market,
                "pain_cluster": spec["pain_cluster"],
                "three_duration_cut_ids": [cut["cut_id"] for cut in pack["cuts"]],
                "amazon_6_8s_objection_steps": {
                    "step3_4_6s_proof_trust": amazon_listing.get("persuasion_chain_6_8s", {}).get("step3_4_6s_proof_trust"),
                    "step4_6_8s_close_cta": amazon_listing.get("persuasion_chain_6_8s", {}).get("step4_6_8s_close_cta"),
                },
                "testing_slot_id": f"T20-VOC-{len(counter_packs) + 1:02d}",
                "human_final_review_required": True,
            },
        })

    cluster_counts = Counter(row["failure_cluster"] for row in reviews)
    result = {
        "filename": filename,
        "summary": {
            "total_rows": total_rows,
            "negative_review_count": len(reviews),
            "competitor_count": len({row["competitor"] for row in reviews}),
            "sources": sorted({row["source"] for row in reviews}),
            "markets": sorted({row["market"] for row in reviews}),
            "failure_cluster_counts": dict(cluster_counts),
            "pii_redaction_count": pii_redactions,
        },
        "reviews": reviews,
        "counter_packs": counter_packs,
        "economics_channel": channel,
        "decision_support_only": True,
        "auto_write_allowed": False,
    }
    serialized = json.dumps(result, ensure_ascii=False)
    leaked_phone = any(len(_phone_digits(match.group(0))) >= 10 for match in _PHONE_RE.finditer(serialized))
    if leaked_phone or _EMAIL_RE.search(serialized) or _HANDLE_RE.search(serialized):
        raise ValueError("PII redaction self-check failed")
    return result
