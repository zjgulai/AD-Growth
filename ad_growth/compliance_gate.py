"""Deterministic four-stage P0 compliance veto gate for NA/EU maternal creative assets."""
import re
from typing import Any

BLOCKED_VETO = "BLOCKED_VETO"
HUMAN_FINAL_REVIEW_REQUIRED = "HUMAN_FINAL_REVIEW_REQUIRED"
REVISE_REQUIRED = "REVISE_REQUIRED"
PASS_PRELIMINARY_SCREEN = "PASS_PRELIMINARY_SCREEN"

_US_INSURANCE_TERMS = (
    "aeroflow",
    "fsa",
    "hsa",
    "$0 through insurance",
    "$0 insurance",
    "us insurance covered",
    "美国医保0元",
)
_FDA_APPROVAL_TERMS = (
    "fda approved",
    "approved by the fda",
    "approved by fda",
    "fda认证包治",
)
_ABSOLUTE_PROMISE_TERMS = (
    "100% painless guaranteed",
    "doubles milk supply in 24 hours",
    "guaranteed 2x milk",
    "零痛感100%包出奶",
)
_MOM_SHAMING_TERMS = (
    "bad mom",
    "failing your baby",
    "starving your baby",
    "不合格妈妈",
    "没奶就是失职",
)
_EXPLICIT_PRIVACY_TERMS = (
    "bare breast close-up",
    "explicit close-up",
    "胸部特写",
    "暴露特写",
)
_COMPETITOR_TRADEMARKS = (
    "eufy",
    "elvie",
    "medela",
    "spectra",
    "willow",
    "lansinoh",
    "philips avent",
)
_COMPETITOR_ATTACK_TERMS = (
    "dangerous",
    "garbage",
    "trash",
    "worst",
    "scam",
    "useless",
    "junk",
    "sucks",
    "leaks everywhere",
    "breaks easily",
    "垃圾",
    "危险",
    "最差",
    "骗局",
    "难用",
)
_HYPE_TERMS = (
    "miracle solution",
    "magic fix",
    "guaranteed results",
)
_BENEFIT_FOCUS_TERMS = (
    "quiet", "low noise", "portable", "cordless", "comfort", "gentle", "suction",
    "capacity", "lightweight", "discreet", "leak", "easy clean", "fast cleanup",
    "support", "seamless", "thoughtful", "practical", "wire free", "wireless",
)
_EU_GREENWASHING_TERMS = (
    "100% eco friendly",
    "planet saving",
    "carbon neutral",
    "纯天然无污染降解",
)
_MEDICAL_VETO_TERMS = (
    "cure mastitis",
    "cures mastitis",
    "curing mastitis",
    "prevent mastitis",
    "prevents mastitis",
    "preventing mastitis",
    "treat mastitis",
    "treats mastitis",
    "treating mastitis",
    "heals clogged ducts",
    "heal clogged ducts",
    "medical treatment",
    "治疗乳腺炎",
    "预防乳腺炎",
    "根治堵奶",
    "消炎治病",
    "mastitis heilen",
    "heilt mastitis",
    "guérir la mastite",
    "guérir la mammite",
    "guérit la mammite",
    "traiter la mammite",
    "prévenir la mammite",
    "prevent sids",
    "cure postpartum depression",
    "预防猝死",
    "治疗产后抑郁",
)
_INFANT_CAMERA_TERMS = (
    "infant",
    "newborn",
    "baby on camera",
    "baby latching",
    "sleeping baby",
    "婴儿出镜",
    "新生儿出镜",
    "宝宝同框",
)
_CERTIFICATION_EVIDENCE_RE = re.compile(
    r"(certified|certification|oeko[- ]?tex|fsc|iso\s*14001|lca|认证)", re.IGNORECASE
)


def _norm(value: str) -> str:
    text = str(value or "").lower().replace("’", "'").replace("‑", "-").replace("–", "-")
    text = text.replace("-", " ")
    return re.sub(r"\s+", " ", text).strip()


def _matched_terms(normalized_text: str, terms: tuple[str, ...] | list[str]) -> list[str]:
    return [term for term in terms if _norm(term) in normalized_text]


_NEGATED_VISUAL_PHRASES = (
    "无婴儿出镜", "没有婴儿出镜", "不含婴儿出镜", "无新生儿出镜", "没有新生儿出镜",
    "无婴儿特写", "无裸露胸部特写", "无胸部特写",
    "no infant on camera", "without infant", "no infant", "no newborn", "without newborn",
    "no baby on camera", "without baby", "no sleeping baby",
)


def _strip_simple_visual_negations(normalized_text: str) -> str:
    cleaned = normalized_text
    for phrase in sorted(_NEGATED_VISUAL_PHRASES, key=len, reverse=True):
        cleaned = cleaned.replace(_norm(phrase), " ")
    return re.sub(r"\s+", " ", cleaned).strip()


def _sku_trust_facts(sku_code: str) -> dict[str, Any]:
    try:
        from ad_growth.content_factory import SKU_TRUST_FACTS

        return SKU_TRUST_FACTS.get(sku_code.upper(), {})
    except Exception:
        return {}


def _fact_numeric_violations(normalized_text: str, sku_code: str) -> list[str]:
    """Reject numeric hardware claims that are absent from or inconsistent with TrustBrief."""
    facts = _sku_trust_facts(sku_code)
    violations: list[str] = []

    def check(unit: str, fact_key: str, label: str) -> None:
        verified = facts.get(fact_key)
        for raw in re.findall(rf"(\d{{2,3}})\s*{unit}", normalized_text):
            value = int(raw)
            if not verified:
                violations.append(f"{raw}{unit} {label} is not present in the verified TrustBrief fact base")
            elif value != int(verified):
                violations.append(f"{raw}{unit} {label} does not match the verified {int(verified)}{unit} fact base")

    check("mmhg", "max_suction_mmhg", "suction claim")
    check("db", "noise_db_max", "noise claim")
    check("ml", "cup_capacity_ml", "capacity claim")

    verified_weight_g = facts.get("weight_g_per_unit") if facts.get("weight_g_per_unit") is not None else facts.get("weight_g")
    for raw in re.findall(r"(\d{2,4})\s*(?:g|grams)\b", normalized_text):
        value = int(raw)
        if not verified_weight_g:
            violations.append(f"{raw}g weight claim is not present in the verified TrustBrief fact base")
        elif value != int(verified_weight_g):
            violations.append(f"{raw}g weight claim does not match the verified {int(verified_weight_g)}g fact base")
    for raw in re.findall(r"(\d+(?:\.\d+)?)\s*(?:lb|pounds?)\b", normalized_text):
        claimed_g = round(float(raw) * 453.59237)
        if not verified_weight_g:
            violations.append(f"{raw}lb weight claim is not present in the verified TrustBrief fact base")
        elif abs(claimed_g - int(verified_weight_g)) > 12:
            violations.append(f"{raw}lb weight claim does not match the verified {int(verified_weight_g)}g fact base")
    return violations


def _has_na_disclosure(normalized_text: str) -> bool:
    return any(term in normalized_text for term in ("#ad", "#momcozypartner", "paid partnership", "sponsored"))


def _has_eu_disclosure(normalized_text: str) -> bool:
    return bool(re.search(r"(?:^|\s|#)(ad|anzeige|publicité|pubblicità|publicidad)(?=$|\s|[.,;:!?])", normalized_text))


def _count_english_words(text: str) -> int:
    return len([token for token in str(text or "").strip().split() if any(ch.isalnum() for ch in token)])


def _hook_word_overflow(raw_text: str, asset_type: str) -> str | None:
    normalized_asset = str(asset_type or "").lower()
    normalized_text = _norm(raw_text)
    explicitly_hook = "hook" in normalized_asset or normalized_text.startswith(("3s hook", "tiktok hook", "three second hook"))
    if not explicitly_hook:
        return None
    words = _count_english_words(raw_text)
    return f"hook_word_count_exceeds_12:{words}" if words > 12 else None


def _benefit_focus_overflow(raw_text: str) -> list[str]:
    """Detect a short hook-style input that stacks more than two benefit claims."""
    nonempty_lines = [x for x in str(raw_text or "").splitlines() if x.strip()]
    if len(nonempty_lines) > 3:
        return []
    overflows: list[str] = []
    for line in re.split(r"[\n.;!?]+", str(raw_text or "").lower()):
        normalized_line = _norm(line)
        hits = [term for term in _BENEFIT_FOCUS_TERMS if _norm(term) in normalized_line]
        if len(hits) > 2:
            overflows.append(f"benefit_focus_overflow:{len(hits)}:{'+'.join(hits[:4])}")
    return overflows


def _gate(gate_id: str, status: str, matched_terms: list[str], safe_rewrite_hint: str, **extra: Any) -> dict[str, Any]:
    return {
        "gate_id": gate_id,
        "status": status,
        "matched_terms": matched_terms,
        "safe_rewrite_hint": safe_rewrite_hint,
        **extra,
    }


def audit_creative_compliance(
    text: str,
    *,
    market: str = "NA",
    sku_code: str = "M5",
    asset_type: str = "paid_ad_script",
    is_creator_ugc: bool = False,
    infant_on_camera: bool = False,
    visual_notes: str = "",
    category_id: str | None = None,
    store: Any = None,
) -> dict[str, Any]:
    """Runs G1-G4 as independent serial vetoes; no persuasive score can offset a P0 block."""
    market = (market or "NA").upper()
    sku_code = (sku_code or "M5").upper()
    if market not in {"NA", "EU"}:
        raise ValueError("market must be NA or EU")
    source_text = str(text or "")
    source_visual = str(visual_notes or "")
    normalized = _norm(source_text)
    normalized_all = _norm(source_text + " " + source_visual)

    g1_matches: list[str] = []
    if market == "EU":
        g1_matches.extend(_matched_terms(normalized, _US_INSURANCE_TERMS))
    if sku_code == "JELLY_BRA" and market == "NA":
        jelly_terms = ("$0 insurance covered pump", "insurance covered pump", "$0 insurance")
        g1_matches.extend(_matched_terms(normalized, jelly_terms))
    g1_matches.extend(_matched_terms(normalized, _FDA_APPROVAL_TERMS))
    g1_matches.extend(_matched_terms(normalized, _ABSOLUTE_PROMISE_TERMS))
    numeric_violations = _fact_numeric_violations(normalized, sku_code)
    g1_matches.extend(numeric_violations)
    g1_matches = list(dict.fromkeys(g1_matches))
    if any(_norm(x) in normalized for x in _US_INSURANCE_TERMS) or market == "EU":
        g1_hint = "欧盟市场无美国 Aeroflow/FSA 医保机制，请切换为 CE/MDR 认证与含 VAT 透明价利益点；NA 仅可在合格泵类产品中使用医保资格自查。"
    elif _matched_terms(normalized, _FDA_APPROVAL_TERMS):
        g1_hint = "将 FDA approved 改为 FDA-registered / FDA-cleared context，并使用 food-grade BPA-free silicone；不得暗示 FDA 认证包治。"
    else:
        g1_hint = "删除绝对化功效或未经核验参数，仅使用 TrustBrief 中的确定性硬件事实。"
    gates = {
        "G1_FACT_ANCHOR": _gate(
            "G1_FACT_ANCHOR",
            "BLOCKED" if g1_matches else "PASS",
            g1_matches,
            g1_hint,
            trust_fact_keys=sorted(_sku_trust_facts(sku_code).keys()),
        )
    }

    shame_hits = _matched_terms(normalized, _MOM_SHAMING_TERMS)
    privacy_hits = _matched_terms(_strip_simple_visual_negations(normalized_all), _EXPLICIT_PRIVACY_TERMS)
    hype_hits = _matched_terms(normalized, _HYPE_TERMS)
    trademark_hits = _matched_terms(normalized, _COMPETITOR_TRADEMARKS)
    attack_hits = _matched_terms(normalized, _COMPETITOR_ATTACK_TERMS)
    disparagement_hits = [f"competitor_trademark_disparagement:{tm}+{attack}" for tm in trademark_hits for attack in attack_hits]
    focus_overflows = _benefit_focus_overflow(source_text)
    hook_overflow = _hook_word_overflow(source_text, asset_type)
    if shame_hits or disparagement_hits:
        g2_status = "BLOCKED"
    elif privacy_hits:
        g2_status = "ESCALATE"
    elif hype_hits or focus_overflows or hook_overflow:
        g2_status = "REVISE"
    else:
        g2_status = "PASS"
    g2_dimensions = {
        "empathy_vs_mom_shaming": "BLOCKED" if shame_hits else "OK",
        "authenticity_not_hype": "REVISE" if hype_hits else "OK",
        "benefit_focus_max_2": "REVISE" if focus_overflows else "OK",
        "hook_word_limit_12": "REVISE" if hook_overflow else "OK",
        "dignity_and_privacy": "ESCALATE" if privacy_hits else "OK",
        "competitor_trademark_no_disparagement": "BLOCKED" if disparagement_hits else "OK",
    }
    gates["G2_BRAND_TONE_4D"] = _gate(
        "G2_BRAND_TONE_4D",
        g2_status,
        list(dict.fromkeys(shame_hits + disparagement_hits + privacy_hits + hype_hits + focus_overflows + ([hook_overflow] if hook_overflow else []))),
        "用共情、克制和隐私尊重重写；不得制造母职羞辱、喂养恐慌、过度暴露特写或竞品商标贬损。",
        dimensions=g2_dimensions,
    )

    green_hits = _matched_terms(normalized, _EU_GREENWASHING_TERMS) if market == "EU" else []
    green_without_certification = [
        term for term in green_hits if not _CERTIFICATION_EVIDENCE_RE.search(source_text)
    ]
    missing_disclosure = False
    if is_creator_ugc:
        missing_disclosure = not (_has_na_disclosure(normalized) if market == "NA" else _has_eu_disclosure(normalized))
    g3_matches = list(dict.fromkeys(green_without_certification))
    if missing_disclosure:
        g3_matches.append("missing_creator_disclosure")
    if green_without_certification:
        g3_status = "BLOCKED"
    elif missing_disclosure:
        g3_status = "REVISE"
    else:
        g3_status = "PASS"
    gates["G3_FTC_GDPR_DISCLOSURE"] = _gate(
        "G3_FTC_GDPR_DISCLOSURE",
        g3_status,
        g3_matches,
        "NA 达人内容补齐 #ad/#MomcozyPartner/paid partnership；EU 补齐 Anzeige/Publicité/Ad 等本地化披露，并为环保主张附具体认证证据。",
        gdpr_Creator_License_Required=bool(market == "EU" and is_creator_ugc),
    )

    medical_hits = _matched_terms(normalized, _MEDICAL_VETO_TERMS)
    infant_hits = _matched_terms(_strip_simple_visual_negations(normalized_all), _INFANT_CAMERA_TERMS)
    infant_escalation = bool(infant_on_camera or infant_hits)
    if medical_hits:
        g4_status = "BLOCKED"
    elif infant_escalation:
        g4_status = "ESCALATE"
    else:
        g4_status = "PASS"
    gates["G4_LEXICON_AND_INFANT_VETO"] = _gate(
        "G4_LEXICON_AND_INFANT_VETO",
        g4_status,
        list(dict.fromkeys(medical_hits + infant_hits)),
        "删除医疗治疗、预防乳腺炎、SIDS 或产后抑郁承诺；婴儿/新生儿出镜必须人工终审并核对仰卧、无松软寝具遮挡、CPSC 安全环境。",
        infant_escalation_triggered=infant_escalation,
        infant_human_review_checklist=[
            "婴儿始终保持仰卧睡姿",
            "画面无松软寝具、枕头或遮挡物",
            "哺乳/同框画面不露点、不制造隐私羞耻",
            "符合 CPSC 安全环境与当地广告平台婴儿出镜政策",
        ] if infant_escalation else [],
    )

    category_redlines: dict[str, Any] = {"category_id": None, "veto_hits": [], "routing_hits": []}
    if category_id and str(category_id).strip().upper() != "ALL":
        from ad_growth.category_projects import evaluate_category_redlines

        category_redlines = evaluate_category_redlines(source_text + " " + source_visual, category_id=category_id, store=store)
        if category_redlines.get("category_id"):
            cat_vetoes = list(category_redlines.get("veto_hits") or [])
            cat_routes = list(category_redlines.get("routing_hits") or [])
            route_terms = [t for r in cat_routes for t in (r.get("matched_terms") or [])]
            if cat_vetoes:
                g5_status = "BLOCKED"
                g5_hint = f"命中【{category_redlines.get('display_name')}】品类 P0 禁词（{', '.join(cat_vetoes)}），请立即删除相关医疗或防猝死承诺。"
            elif cat_routes:
                g5_status = "REVISE"
                g5_hint = "；".join(f"建议跨款导流至 {r['target_sku']}：{r['rule_note']}" for r in cat_routes)
            else:
                g5_status = "PASS"
                g5_hint = "品类专属红线锁与跨款导流规则核验通过。"
            gates["G5_CATEGORY_REDLINES"] = _gate(
                "G5_CATEGORY_REDLINES",
                g5_status,
                list(dict.fromkeys(cat_vetoes + route_terms)),
                g5_hint,
                category_id=category_redlines["category_id"],
                routing_suggestions=cat_routes,
            )

    blocking_gates = [gid for gid, gate in gates.items() if gate["status"] == "BLOCKED"]
    revise_gates = [gid for gid, gate in gates.items() if gate["status"] == "REVISE"]
    escalate_gates = [gid for gid, gate in gates.items() if gate["status"] == "ESCALATE"]
    if blocking_gates:
        verdict = BLOCKED_VETO
    elif infant_escalation or escalate_gates:
        verdict = HUMAN_FINAL_REVIEW_REQUIRED
    elif revise_gates:
        verdict = REVISE_REQUIRED
    else:
        verdict = PASS_PRELIMINARY_SCREEN

    return {
        "verdict": verdict,
        "can_publish_auto": False,
        "auto_publish_note": "机器初筛通过 · 遵循自动度量只做初筛原则，上线前请完成常规发布确认。",
        "can_stage_to_kb": verdict != BLOCKED_VETO,
        "market": market,
        "sku_code": sku_code,
        "asset_type": asset_type,
        "is_creator_ugc": bool(is_creator_ugc),
        "gates": gates,
        "blocking_gates": blocking_gates,
        "blocked_gates": list(blocking_gates),
        "revise_gates": revise_gates,
        "escalate_gates": escalate_gates,
        "infant_escalation_triggered": infant_escalation,
        "competitor_trademark_disparagement": {
            "rule_id": "COMPETITOR_TRADEMARK_DISPARAGEMENT",
            "detected": bool(disparagement_hits),
            "matched_terms": list(disparagement_hits),
            "safe_rewrite_direction": "remove competitor trademarks and attacks; compare category-level pain points with measured facts instead",
        },
        "snippet": re.sub(r"\s+", " ", source_text).strip()[:280],
        **(
            {
                "category_id": category_redlines["category_id"],
                "category_veto_matches": category_redlines.get("veto_hits", []),
                "category_routing_suggestions": category_redlines.get("routing_hits", []),
            }
            if category_redlines.get("category_id")
            else {}
        ),
    }
