"""Deterministic TrustBrief fact base and NA/EU maternal content factory."""
import copy
from typing import Any

# Numeric product facts below come from the v4.2 task contract. Fields that are
# not verified remain None and are omitted from generated proof copy.
SKU_TRUST_FACTS: dict[str, dict[str, Any]] = {
    "M9": {
        "display_name": "Momcozy M9 Mobile Flow App Flagship",
        "short_name": "M9 Mobile Flow",
        "category": "wearable breast pump",
        "max_suction_mmhg": 300,
        "noise_db_max": None,
        "cup_capacity_ml": 150,
        "weight_g": None,
        "parts_to_wash": None,
        "mode_count": 3,
        "key_materials": ["food-grade BPA-free silicone"],
        "design_facts": ["App-controlled variable pumping rhythm", "hospital-grade suction positioning"],
        "device_class_na": "FDA Class II registered / cleared breast-pump context",
        "eu_compliance": ["CE/MDR positioning", "LFGB/BPA-free food-contact materials"],
        "insurance_eligible": True,
        "return_policy": "transparent warranty and return terms shown on the final PDP",
    },
    "M5": {
        "display_name": "Momcozy M5 All-in-One DoubleFit",
        "short_name": "M5 All-in-One",
        "category": "wearable breast pump",
        "max_suction_mmhg": None,
        "noise_db_max": 45,
        "cup_capacity_ml": None,
        "weight_g": 230,
        "parts_to_wash": 4,
        "mode_count": None,
        "key_materials": ["DoubleFit soft-hard dual silicone flange", "food-grade BPA-free silicone"],
        "design_facts": ["all-in-one wearable format"],
        "device_class_na": "FDA Class II registered / cleared breast-pump context",
        "eu_compliance": ["CE/MDR positioning", "LFGB/BPA-free food-contact materials"],
        "insurance_eligible": True,
        "return_policy": "transparent warranty and return terms shown on the final PDP",
    },
    "S12_PRO": {
        "display_name": "Momcozy S12 Pro Dual-Cup Workhorse",
        "short_name": "S12 Pro",
        "category": "wearable breast pump",
        "max_suction_mmhg": None,
        "noise_db_max": None,
        "cup_capacity_ml": None,
        "weight_g": None,
        "parts_to_wash": None,
        "mode_count": None,
        "key_materials": ["24mm soft silicone flange", "food-grade BPA-free silicone"],
        "design_facts": ["dual-seal flange", "high-value workhorse positioning", "few parts easy clean"],
        "device_class_na": "FDA Class II registered / cleared breast-pump context",
        "eu_compliance": ["CE/MDR positioning", "LFGB/BPA-free food-contact materials"],
        "insurance_eligible": True,
        "return_policy": "transparent warranty and return terms shown on the final PDP",
    },
    "AIR_1": {
        "display_name": "Momcozy Air 1 Ultra-Slim Discreet Pump",
        "short_name": "Air 1",
        "category": "wearable breast pump",
        "max_suction_mmhg": None,
        "noise_db_max": 42,
        "cup_capacity_ml": None,
        "weight_g": None,
        "parts_to_wash": None,
        "mode_count": None,
        "key_materials": ["ultra-slim body", "food-grade BPA-free silicone"],
        "design_facts": ["ultra-thin invisible fit", "wireless charging case scenario"],
        "device_class_na": "FDA Class II registered / cleared breast-pump context",
        "eu_compliance": ["CE/MDR positioning", "LFGB/BPA-free food-contact materials"],
        "insurance_eligible": True,
        "return_policy": "transparent warranty and return terms shown on the final PDP",
    },
    "V2": {
        "display_name": "Momcozy V2 Hospital-Grade Pocket Portable",
        "short_name": "V2 Pocket Portable",
        "category": "portable breast pump",
        "max_suction_mmhg": None,
        "noise_db_max": None,
        "cup_capacity_ml": None,
        "weight_g": None,
        "parts_to_wash": None,
        "mode_count": None,
        "key_materials": ["food-grade BPA-free silicone"],
        "design_facts": ["hospital-grade emptying positioning", "pocket motor format"],
        "device_class_na": "FDA Class II registered / cleared breast-pump context",
        "eu_compliance": ["CE/MDR positioning", "LFGB/BPA-free food-contact materials"],
        "insurance_eligible": True,
        "return_policy": "transparent warranty and return terms shown on the final PDP",
    },
    "JELLY_BRA": {
        "display_name": "Momcozy Jelly Strip Seamless Nursing Bra (2-Pack)",
        "short_name": "Jelly Strip Nursing Bra",
        "category": "seamless nursing bra",
        "max_suction_mmhg": None,
        "noise_db_max": None,
        "cup_capacity_ml": None,
        "weight_g": None,
        "parts_to_wash": None,
        "mode_count": None,
        "key_materials": ["Jelly Strip 360° wire-free support", "OEKO-TEX skin-friendly fabric"],
        "design_facts": ["seamless no-wire nursing support", "not an insurance-covered pump"],
        "device_class_na": "non-medical nursing apparel; not an insurance-covered pump",
        "eu_compliance": ["OEKO-TEX skin-friendly fabric positioning", "textile compliance positioning"],
        "insurance_eligible": False,
        "return_policy": "transparent apparel return terms shown on the final PDP",
    },
}

MATERNAL_PERSONA_SLICES: dict[str, dict[str, Any]] = {
    "first_time_expecting": {
        "label": "首胎准妈妈 · 28-38周待产",
        "label_en": "first-time expecting mothers in late pregnancy",
        "core_anxiety": "怕痛、选错焦虑、待产包准备压力，以及不确定产后能否驾驭吸乳流程。",
        "decision_driver": "温和上手、柔软触感、清晰教程、低心理门槛和可核对硬件事实。",
        "language_rules": "用安抚、陪伴和逐步解释；禁止混用职场开会黑话，禁止制造没准备好就会失败的恐慌。",
        "proof_focus": "柔软硅胶、清晰模式、低噪和可验证硬件事实",
        "proof_focus_en": "soft silicone, clear modes, low noise, and verified hardware facts",
    },
    "second_time_working": {
        "label": "二胎/职场背奶妈妈 · 产后返岗",
        "label_en": "working mothers returning after a second baby",
        "core_anxiety": "会议静音隐形、弯腰抱娃防漏、少洗零件省时，以及通勤包负担。",
        "decision_driver": "效率、隐蔽、少配件、快速复位、低噪和明确时间收益。",
        "language_rules": "用直接、干练、时间账本式语言；禁止写新手待产懵懂语态，禁止用愧疚绑架职场妈妈。",
        "proof_focus": "低噪、便携、防漏、少清洗部件和节律稳定",
        "proof_focus_en": "low noise, portability, leak protection, fewer washable parts, and rhythm stability",
    },
    "gift_buyer": {
        "label": "送礼人群 / 伴侣家人 · Baby Shower",
        "label_en": "partners and family choosing a baby-shower gift",
        "core_anxiety": "送礼体面但不踩雷、尺码普适、榜单口碑和不了解泌乳术语。",
        "decision_driver": "体面、实用、低决策成本、透明售后、尺码/法兰适配提示和不冒犯收礼人。",
        "language_rules": "用礼物场景和心意表达；禁止堆砌晦涩吸乳生理术语，禁止替收礼妈妈做喂养立场判断。",
        "proof_focus": "通用实用性、包装心意、透明试用与退换边界",
        "proof_focus_en": "practical everyday use, thoughtful packaging, and transparent trial or return boundaries",
    },
}
PERSONA_SLICES = MATERNAL_PERSONA_SLICES

ALLOWED_PAIN_POINTS = (
    "pain_anxiety",
    "noise_discretion",
    "assembly_friction",
    "time_poverty",
    "leak_protection",
    "gift_confidence",
    # v4.2 initial UI aliases retained for backward compatibility.
    "painful_suction",
    "assembly",
    "noise_embarrassment",
)
_PAIN_ALIASES = {
    "painful_suction": "pain_anxiety",
    "assembly": "assembly_friction",
    "noise_embarrassment": "noise_discretion",
}
_PAIN_LABELS = {
    "pain_anxiety": "fear of harsh suction",
    "noise_discretion": "noise embarrassment",
    "assembly_friction": "assembly anxiety",
    "time_poverty": "time poverty",
    "leak_protection": "leak anxiety",
    "gift_confidence": "gift-choice uncertainty",
}

_SHARED_DO_NOT_SHOOT = [
    "禁拍医疗诊室白大褂误导处方",
    "禁拍不安全婴儿趴睡同框",
    "禁拍婴儿哺乳露点或裸露胸部特写",
    "禁拍母乳/奶粉喂养选择的羞辱式对照",
]

_PERSONA_HOOKS: dict[str, list[dict[str, Any]]] = {
    "first_time_expecting": [
        {
            "hook_en": "Nervous about pumping? Soft silicone meets verified suction.",
            "hook_zh": "第一次吸乳会痛吗？先看柔软硅胶和可核验事实。",
            "benefit_tags": ["soft_comfort", "verified_suction"],
            "first_3s_visual_action": "一只手缓慢展开柔软硅胶法兰，随后切到清晰模式按钮。",
        },
        {
            "hook_en": "Start gently, see the fit, and pump without guesswork.",
            "hook_zh": "轻柔开始，看清贴合，不再靠猜。",
            "benefit_tags": ["gentle_start", "clear_fit"],
            "first_3s_visual_action": "近景展示法兰贴合示意线与档位逐级点亮。",
        },
        {
            "hook_en": "A calmer first pump, built around real postpartum bodies.",
            "hook_zh": "第一台吸奶器，可以温和一点，也清楚一点。",
            "benefit_tags": ["calm_start"],
            "first_3s_visual_action": "整洁台面上依次摆放主机、杯体和简明快速指南。",
        },
    ],
    "second_time_working": [
        {
            "hook_en": "Pump quietly through meetings, then rinse fewer parts.",
            "hook_zh": "会议间隙安静完成，清洗步骤更少。",
            "benefit_tags": ["quiet_discretion", "fast_cleanup"],
            "first_3s_visual_action": "通勤包侧袋合拢，办公室桌面只露出简洁水杯大小的设备。",
        },
        {
            "hook_en": "Commute-light pumping power without the outlet hunt.",
            "hook_zh": "通勤更轻，不再满办公室找插座。",
            "benefit_tags": ["portable_power", "cordless"],
            "first_3s_visual_action": "地铁通勤包、办公桌和家用充电座三连快切。",
        },
        {
            "hook_en": "Keep your schedule; let pumping fit between calls.",
            "hook_zh": "日程不打乱，吸乳嵌进会议间隙。",
            "benefit_tags": ["schedule_fit"],
            "first_3s_visual_action": "日历会议间隙倒计时条推进，双手快速完成收纳。",
        },
    ],
    "gift_buyer": [
        {
            "hook_en": "Give a pump that feels thoughtful, not clinical.",
            "hook_zh": "送一份贴心但不冰冷的产后实用礼。",
            "benefit_tags": ["thoughtful_gift", "practical"],
            "first_3s_visual_action": "礼盒开盖，配件整齐呈现，卡片上不写任何喂养评判。",
        },
        {
            "hook_en": "A practical gift for feeding plans and midnight weeks.",
            "hook_zh": "比花束更实用的礼物，陪她度过深夜几周。",
            "benefit_tags": ["practical_gift"],
            "first_3s_visual_action": "礼物从包装转为床头柜上的夜间备用场景。",
        },
        {
            "hook_en": "Skip flowers. Give comfort she will actually use.",
            "hook_zh": "少一束花，多一件她真的会用到的支持。",
            "benefit_tags": ["useful_comfort"],
            "first_3s_visual_action": "鲜花淡出，简洁礼盒和可阅读快速指南进入画面。",
        },
    ],
}

_PERSONA_INTERRUPTIONS: dict[str, dict[str, str]] = {
    "first_time_expecting": {
        "negating_default_assumption": "第一次吸乳一定只能靠忍痛试错吗？答案是否定的：先理解贴合、档位和指南，再决定是否适合。",
        "sensory_dissonance": "为什么柔软硅胶也可以承担稳定贴合，而不是越硬越有效？用事实替代恐惧。",
        "boundary_projection": "如果产前只准备一件事，哪件能降低产后第一周的未知感？先看懂最小上手路径。",
        "conditional_loop": "先看懂模式，再调档位；如果仍然不确定，停下来重看快速指南，而不是硬忍。",
    },
    "second_time_working": {
        "negating_default_assumption": "背奶一定要牺牲整场会议和午休吗？先核算清洗、收纳和静音的时间成本。",
        "sensory_dissonance": "为什么低存在感设备反而更可能融入高频工作日？因为它减少环境摩擦，而不是增加注意力负担。",
        "boundary_projection": "如果通勤包只能少一件负担，应该先减少重量、清洗步骤，还是找插座的概率？",
        "conditional_loop": "会议前列好节律；如果时间不足，就缩短流程而不是牺牲卫生。",
    },
    "gift_buyer": {
        "negating_default_assumption": "送母婴礼物一定要懂所有泌乳术语才算用心吗？不需要，透明适配与低压力更重要。",
        "sensory_dissonance": "为什么一件看起来克制的礼物，可能比夸张礼盒更常被使用？因为它尊重收礼人的节奏。",
        "boundary_projection": "如果只能送一件产后高频用品，它该解决情绪压力还是流程摩擦？",
        "conditional_loop": "先确认她的喂养计划；如果不确定，选择低压力、可核对、可退换的实用方案。",
    },
}


def count_english_words(text: str) -> int:
    return len([token for token in str(text or "").strip().split() if any(ch.isalnum() for ch in token)])


def validate_tiktok_hook_contract(hooks: list[dict[str, Any]]) -> list[str]:
    violations: list[str] = []
    for idx, hook in enumerate(hooks, 1):
        words = count_english_words(hook.get("hook_en", hook.get("text", "")))
        if words > 12:
            violations.append(f"hook_{idx}_has_{words}_words")
        if len(hook.get("benefit_tags") or []) > 2:
            violations.append(f"hook_{idx}_has_{len(hook.get('benefit_tags') or [])}_benefit_tags")
    return violations


def _normalize_inputs(sku_code: str, market: str, persona_slice: str, pain_angle: str) -> tuple[str, str, str, str]:
    sku = (sku_code or "M5").upper()
    market_norm = (market or "NA").upper()
    persona = persona_slice or "second_time_working"
    pain = pain_angle or "noise_discretion"
    pain = _PAIN_ALIASES.get(pain, pain)
    if sku not in SKU_TRUST_FACTS:
        raise ValueError(f"unsupported sku_code: {sku}")
    if market_norm not in {"NA", "EU"}:
        raise ValueError("market must be NA or EU")
    if persona not in MATERNAL_PERSONA_SLICES:
        raise ValueError(f"unsupported persona_slice: {persona}")
    if pain not in {x for x in ALLOWED_PAIN_POINTS if x not in _PAIN_ALIASES}:
        raise ValueError("pain_angle must be one of pain_anxiety, noise_discretion, assembly_friction, time_poverty, leak_protection, gift_confidence")
    return sku, market_norm, persona, pain


def _objective_fact_lines(facts: dict[str, Any]) -> list[str]:
    lines: list[str] = []
    if facts.get("max_suction_mmhg"):
        lines.append(f"Verified maximum suction: -{facts['max_suction_mmhg']}mmHg.")
    if facts.get("noise_db_max"):
        lines.append(f"Verified noise fact: <{facts['noise_db_max']}dB in the product fact base.")
    if facts.get("cup_capacity_ml"):
        lines.append(f"Verified cup capacity: {facts['cup_capacity_ml']}ml.")
    if facts.get("weight_g"):
        lines.append(f"Verified approximate weight: about {facts['weight_g']}g.")
    if facts.get("parts_to_wash"):
        lines.append(f"Verified cleaning design: {facts['parts_to_wash']} washable parts.")
    if facts.get("mode_count"):
        lines.append(f"Verified mode count: {facts['mode_count']} modes.")
    if facts.get("key_materials"):
        lines.append("Materials: " + ", ".join(facts["key_materials"]) + ".")
    if facts.get("design_facts"):
        lines.append("Design facts: " + ", ".join(facts["design_facts"]) + ".")
    return lines


def _market_anchor_lines(facts: dict[str, Any], market: str) -> list[str]:
    if market == "NA":
        lines = [
            facts["device_class_na"],
            "IBCLC-backed lactation education is framed as support, not diagnosis or treatment.",
            "FTC creator disclosure: use #ad, #MomcozyPartner, or paid partnership whenever the asset is creator UGC.",
        ]
        if facts.get("insurance_eligible"):
            lines.insert(2, "Aeroflow / FSA / HSA eligibility self-check may be referenced for eligible pump buyers.")
        return lines
    return [
        "CE/MDR positioning and food-contact material compliance must be stated without implying disease treatment.",
        "LFGB/BPA-free material language may be used only within the verified fact base.",
        "Prices must be transparent and VAT-inclusive; never import the US insurance mechanism into EU creative.",
        "Environmental claims require named certification or lifecycle evidence.",
        "Creator UGC requires localized disclosure such as Anzeige, Publicité, Pubblicità, Publicidad, or Ad.",
    ]


def _market_redlines(facts: dict[str, Any], market: str) -> list[str]:
    if market == "NA":
        redlines = [
            "Never say FDA approved; use FDA-registered / FDA-cleared context only.",
            "Never claim mastitis, clogged ducts, postpartum depression, or SIDS treatment/prevention.",
            "Never use mom-shaming, feeding fear, or guaranteed milk-output claims.",
        ]
        if not facts.get("insurance_eligible"):
            redlines.append("Never frame this apparel SKU as a $0 insurance-covered pump.")
        return redlines
    return [
        "Never import Aeroflow, FSA, HSA, or US $0-insurance mechanisms into EU creative.",
        "Never use broad environmental claims without named certification or lifecycle evidence.",
        "Never claim disease treatment or FDA approval; use CE/MDR and material-compliance context only.",
        "Creator UGC requires localized advertising disclosure.",
    ]


def _trust_brief(sku: str, market: str) -> dict[str, Any]:
    facts = copy.deepcopy(SKU_TRUST_FACTS[sku])
    return {
        "sku_code": sku,
        "market": market,
        "product_display_name": facts["display_name"],
        "category": facts["category"],
        "objective_parameter_facts": _objective_fact_lines(facts),
        "market_specific_fact_anchors": _market_anchor_lines(facts, market),
        "market_forbidden_redlines": _market_redlines(facts, market),
        "verified_specifications": facts,
        "fabrication_guardrail": "Only the deterministic fact base above may be used as numeric or regulatory proof. Unverified numeric fields are omitted rather than invented.",
    }


def _persona_hooks(persona: str, facts: dict[str, Any]) -> list[dict[str, Any]]:
    hooks = copy.deepcopy(_PERSONA_HOOKS[persona])
    if facts.get("max_suction_mmhg") and persona == "first_time_expecting":
        hooks[0]["hook_en"] = f"Nervous about pumping? Soft silicone meets verified -{facts['max_suction_mmhg']}mmHg suction."
    elif facts.get("noise_db_max") and persona == "second_time_working":
        hooks[0]["hook_en"] = f"Pump under {facts['noise_db_max']}dB, then rinse fewer parts."
    for hook in hooks:
        hook["word_count"] = count_english_words(hook["hook_en"])
        hook["do_not_shoot_list"] = list(_SHARED_DO_NOT_SHOOT)
        # Backward-compatible aliases used by the first v4.2 frontend draft.
        hook["text"] = hook["hook_en"]
        hook["first_visual_action"] = hook["first_3s_visual_action"]
    violations = validate_tiktok_hook_contract(hooks)
    if violations:
        raise RuntimeError("internal hook template violates hard contract: " + ",".join(violations))
    return hooks


def _fact_proof_sentence(facts: dict[str, Any], persona: str) -> str:
    parts: list[str] = []
    if facts.get("max_suction_mmhg"):
        parts.append(f"verified -{facts['max_suction_mmhg']}mmHg suction")
    if facts.get("noise_db_max"):
        parts.append(f"<{facts['noise_db_max']}dB low-noise positioning")
    if facts.get("cup_capacity_ml"):
        parts.append(f"{facts['cup_capacity_ml']}ml cup capacity")
    if facts.get("weight_g"):
        parts.append(f"about {facts['weight_g']}g per unit")
    if facts.get("parts_to_wash"):
        parts.append(f"{facts['parts_to_wash']} washable parts")
    if facts.get("design_facts"):
        parts.extend(str(x) for x in facts["design_facts"][:1])
    if facts.get("key_materials"):
        parts.append(str(facts["key_materials"][0]))
    if parts:
        return "Built around " + ", ".join(parts[:2]) + "."
    return "Built only on the verified product fact base."


def _ad_copy_4d(sku: str, market: str, persona: str, pain: str, facts: dict[str, Any], competitor: str, is_creator_ugc: bool) -> dict[str, str]:
    persona_info = MATERNAL_PERSONA_SLICES[persona]
    pain_label = _PAIN_LABELS[pain]
    proof = _fact_proof_sentence(facts, persona)
    disclosure_na = "#MomcozyPartner #ad " if is_creator_ugc else ""
    disclosure_eu = "Anzeige | CE-konform · inkl. MwSt. " if is_creator_ugc else ""
    if market == "NA":
        offer = (
            "Before checkout, use the Aeroflow or FSA/HSA eligibility self-check where available."
            if facts.get("insurance_eligible") else
            "Use the transparent accessory bundle and apparel return terms before checkout."
        )
        regulatory = "FDA-registered / FDA-cleared context; never a disease-treatment promise."
    else:
        offer = "Transparent VAT-inclusive pricing with clear warranty and return terms."
        regulatory = "CE/MDR positioning with LFGB/BPA-free material language; no US insurance mechanism."
    prefix = disclosure_na if market == "NA" else disclosure_eu
    return {
        "pain_proof_opening": f"{prefix}For {persona_info['label_en']}: {pain_label} is real, but the answer is calm design—not pressure or shame.",
        "lifestyle_freedom": f"{prefix}Show the product in a real routine shaped by {persona_info['proof_focus_en']}, then return attention to the mother's own feeding plan.",
        "rational_spec_comparison": f"{prefix}Compare verified evidence—not vague premium claims—when evaluating {competitor} alternatives. {proof}",
        "trust_value_offer_cta": f"{prefix}{offer} {regulatory} Learn the fit, review the quick-start guide, and choose only if it matches your feeding plan.",
    }


def _listing_chain(persona: str, facts: dict[str, Any], market: str) -> dict[str, str]:
    proof = _fact_proof_sentence(facts, persona)
    market_close = "transparent warranty, return terms, and feeding-plan choice" if market == "NA" else "VAT-transparent pricing, warranty terms, and feeding-plan choice"
    if persona == "first_time_expecting":
        return {
            "step1_0_2s_scene": "孕晚期准备清单很满，先把“不会用、怕疼痛”的未知感降下来。",
            "step2_2_4s_pain_voc": "VoC 痛点命中：新手不是不努力，而是缺少一条清楚、温和、可复核的上手路径。",
            "step3_4_6s_proof_trust": proof,
            "step4_6_8s_close_cta": f"决策收束到{market_close}，不使用功效保证。",
        }
    if persona == "second_time_working":
        return {
            "step1_0_2s_scene": "会议、通勤和背奶清洗叠加时，真正稀缺的是可预期的时间。",
            "step2_2_4s_pain_voc": "VoC 痛点命中：静音隐形、弯腰抱娃防漏、少洗零件，是职场背奶的真实三连压。",
            "step3_4_6s_proof_trust": proof,
            "step4_6_8s_close_cta": f"行动号召落在查看规格、对照工作场景和{market_close}，不用愧疚推动下单。",
        }
    return {
        "step1_0_2s_scene": "想送一份真正会被用到的产后礼物，先避开漂亮但闲置的摆件。",
        "step2_2_4s_pain_voc": "VoC 痛点命中：送礼者怕不懂术语、怕尺码不合、怕好意变成压力。",
        "step3_4_6s_proof_trust": proof,
        "step4_6_8s_close_cta": f"收尾说明{market_close}，并提醒先核对收礼人的喂养计划。",
    }


def _bullets_5_slot(sku: str, persona: str, facts: dict[str, Any], market: str) -> list[dict[str, str]]:
    info = MATERNAL_PERSONA_SLICES[persona]
    fact_sentence = _fact_proof_sentence(facts, persona)
    market_fact = (
        "FDA-registered / FDA-cleared context with FTC-ready disclosure language."
        if market == "NA" else
        "CE/MDR positioning, LFGB/BPA-free material language, and VAT-transparent buying context."
    )
    package_line = "Review the fit guide, package list, and available sizing options before gifting." if persona == "gift_buyer" else "Review the quick-start guide, package list, and transparent warranty terms."
    return [
        {"slot": "emotion_resonance", "title": "Built for the real anxiety", "text": f"{info['label']}的核心阻力被正面承认：{info['core_anxiety']} 但文案只提供支持，不制造羞耻。"},
        {"slot": "scenario_liberation", "title": "Scenario fit", "text": f"围绕{info['decision_driver']}设计表达，突出{info['proof_focus']}，不跨区混用市场机制。"},
        {"slot": "core_performance_proof", "title": "Verified specification", "text": fact_sentence},
        {"slot": "trust_anxiety_removal", "title": "Trust without medical promises", "text": f"{market_fact} Content stays educational and does not diagnose, treat, cure, or prevent disease."},
        {"slot": "purchase_close_package_list", "title": "Low-pressure decision", "text": f"{package_line} Review {facts['return_policy']}."},
    ]


def _title_3_segments(sku: str, persona: str, facts: dict[str, Any], market: str) -> str:
    use_phrase = {
        "first_time_expecting": "Gentle First-Pump Setup",
        "second_time_working": "Discreet Workday Pumping",
        "gift_buyer": "Thoughtful Practical Gift",
    }[persona]
    proof = "BPA-Free Silicone"
    if facts.get("noise_db_max"):
        proof = f"<{facts['noise_db_max']}dB Low-Noise Design"
    elif facts.get("max_suction_mmhg"):
        proof = f"Verified -{facts['max_suction_mmhg']}mmHg Suction"
    market_suffix = "FDA-Registered Context" if market == "NA" else "CE/MDR VAT-Inclusive EU"
    return f"Momcozy {facts['short_name']} | {use_phrase} | {proof} · {market_suffix}"


def _visual_art_direction(hooks: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "hero_image_direction": "破除冷白医疗器械 45° 疲劳墙：使用真实家居/通勤/礼赠场景、暖白自然光、手部操作细节与清晰配件秩序；不使用夸张裸露或诊室化视觉。",
        "a_plus_modules": [
            {"module": "A+ 01 Scene", "purpose": "0-2s 场景破冰，先承认目标人群的真实压力。"},
            {"module": "A+ 02 Pain VOC", "purpose": "2-4s 用用户语言命中痛点，不羞辱、不恐吓。"},
            {"module": "A+ 03 Proof", "purpose": "4-6s 展示 SKU 事实底座、认证语境与透明边界。"},
            {"module": "A+ 04 Close", "purpose": "6-8s 收束到包装清单、保修退换和自主喂养选择。"},
        ],
        "do_not_shoot_list": list(_SHARED_DO_NOT_SHOOT),
        "approved_first_actions": [h["first_3s_visual_action"] for h in hooks],
        "infant_policy": "任何婴儿或新生儿画面强制人工终审；本机器流程不得自动放行。",
    }


def generate_trust_content_pack(
    sku_code: str = "M5",
    market: str = "NA",
    persona_slice: str = "second_time_working",
    pain_angle: str = "noise_discretion",
    competitor: str = "Elvie",
    is_creator_ugc: bool = False,
    infant_on_camera: bool = False,
    *,
    maternal_persona: str | None = None,
    pain_point_focus: str | None = None,
) -> dict[str, Any]:
    """Generate a deterministic TrustBrief + content package, then screen it through G1-G4."""
    from ad_growth.compliance_gate import audit_creative_compliance

    # The first implementation draft used maternal_persona/pain_point_focus;
    # accept those aliases while making persona_slice/pain_angle canonical.
    persona_input = maternal_persona or persona_slice
    pain_input = pain_point_focus or pain_angle
    sku, market_norm, persona, pain = _normalize_inputs(sku_code, market, persona_input, pain_input)
    competitor_norm = str(competitor or "Elvie").strip()
    if not competitor_norm or len(competitor_norm) > 80:
        raise ValueError("competitor must be 1-80 characters")
    facts = SKU_TRUST_FACTS[sku]
    trust_brief = _trust_brief(sku, market_norm)
    hooks = _persona_hooks(persona, facts)
    visual_direction = _visual_art_direction(hooks)
    ad_copy = _ad_copy_4d(sku, market_norm, persona, pain, facts, competitor_norm, is_creator_ugc)
    chain = _listing_chain(persona, facts, market_norm)
    listing = {
        "persuasion_chain_6_8s": chain,
        "listing_chain_6_8s": dict(chain),
        "interruption_4_questions": copy.deepcopy(_PERSONA_INTERRUPTIONS[persona]),
        "title_3_segment": _title_3_segments(sku, persona, facts, market_norm),
        "bullets_5_slot": _bullets_5_slot(sku, persona, facts, market_norm),
        "visual_art_direction": visual_direction,
        # Backward-compatible first-draft aliases.
        "interruption_questions": copy.deepcopy(_PERSONA_INTERRUPTIONS[persona]),
        "title_3_segments": _title_3_segments(sku, persona, facts, market_norm),
    }
    audit_fragments: list[str] = []
    audit_fragments.extend(h["hook_en"] for h in hooks)
    audit_fragments.extend(ad_copy.values())
    audit_fragments.append(listing["title_3_segment"])
    audit_fragments.extend(chain.values())
    audit_fragments.extend(b["title"] + " " + b["text"] for b in listing["bullets_5_slot"])
    verdict = audit_creative_compliance(
        "\n".join(audit_fragments),
        market=market_norm,
        sku_code=sku,
        asset_type="trust_content_pack",
        is_creator_ugc=is_creator_ugc,
        infant_on_camera=infant_on_camera,
        visual_notes="\n".join(visual_direction["approved_first_actions"]),
    )
    return {
        "trust_brief": trust_brief,
        "persona_slice": copy.deepcopy(MATERNAL_PERSONA_SLICES[persona]),
        "persona_key": persona,
        "sku_code": sku,
        "market": market_norm,
        "pain_angle": pain,
        "competitor": competitor_norm,
        "competitor_frame": competitor_norm,
        "tiktok_3s_hooks": hooks,
        "tiktok_3s_hook_matrix": hooks,
        "hook_variants": hooks,
        "paid_ad_copy_4d": ad_copy,
        "amazon_listing_persuasion": listing,
        "visual_art_direction": visual_direction,
        "compliance_verdict": verdict,
        "generation_contract": {
            "hook_word_limit": 12,
            "max_benefit_tags_per_hook": 2,
            "persona_chains_must_not_be_shared": True,
            "machine_output_is_preliminary_reference_only": True,
            "human_final_confirmation_required_before_publish": True,
        },
    }


def generate_amazon_listing_persuasion_chain(
    sku_code: str = "M9",
    market: str = "NA",
    persona_slice: str = "first_time_expecting",
    *,
    maternal_persona: str | None = None,
) -> dict[str, Any]:
    persona_input = maternal_persona or persona_slice
    pack = generate_trust_content_pack(sku_code, market, persona_input, "noise_discretion")
    return {
        "sku_code": pack["trust_brief"]["sku_code"],
        "market": pack["trust_brief"]["market"],
        "persona_slice": persona_input,
        **pack["amazon_listing_persuasion"],
        "compliance_verdict": pack["compliance_verdict"],
    }


def list_personas_and_fact_base() -> dict[str, Any]:
    return {
        "sku_trust_facts": copy.deepcopy(SKU_TRUST_FACTS),
        "SKU_TRUST_FACTS": copy.deepcopy(SKU_TRUST_FACTS),
        "persona_slices": copy.deepcopy(MATERNAL_PERSONA_SLICES),
        "PERSONA_SLICES": copy.deepcopy(MATERNAL_PERSONA_SLICES),
        "maternal_persona_slices": copy.deepcopy(MATERNAL_PERSONA_SLICES),
        "pain_angle_options": ["pain_anxiety", "noise_discretion", "assembly_friction", "time_poverty", "leak_protection", "gift_confidence"],
        "pain_point_focus_options": ["pain_anxiety", "noise_discretion", "assembly_friction", "time_poverty", "leak_protection", "gift_confidence"],
        "hook_contract": {"max_english_words": 12, "max_benefit_tags": 2},
    }
