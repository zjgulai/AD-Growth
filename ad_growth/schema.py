from typing import Literal
from pydantic import BaseModel, Field

HookArchetype = Literal[
    "problem_callout",
    "bold_claim",
    "us_vs_them_comparison",
    "curiosity_demo",
    "social_proof_lead",
    "offer_first",
    "flat_open",
]

CreativeFormat = Literal[
    "ugc_mom_testimonial",
    "split_screen_comparison",
    "extreme_product_demo",
    "doctor_expert_talk",
    "lifestyle_aspiration",
    "static_feature_callout",
    "catalog_offer",
]

OfferType = Literal[
    "no_offer",
    "percent_off",
    "dollar_off",
    "bundle_gift",
    "insurance_free_claim",
    "subscribe_save",
]

CTAIntent = Literal[
    "direct_purchase",
    "check_insurance_eligibility",
    "learn_educate",
    "take_pump_quiz",
]

AwarenessStage = Literal[
    "unaware",
    "problem_aware",
    "solution_aware",
    "product_aware",
    "most_aware",
]

FunnelLayer = Literal[
    "tof_acquisition",
    "mof_education",
    "bof_retargeting",
]

ClaimRisk = Literal[
    "none",
    "moderate_exaggeration",
    "high_fda_medical_risk",
]

MessageMatch = Literal[
    "MATCHES",
    "BREAKS_OFFER",
    "BREAKS_INSURANCE_PATH",
    "BREAKS_PAIN_POINT",
    "DEAD_LINK",
]

PainPointCluster = Literal[
    "flange_pain_comfort",
    "cold_shield_heating",
    "leaking_spill",
    "noise_discretion",
    "low_supply_suction",
    "cleaning_hassle",
    "hands_free_mobility",
]

MaternalPersona = Literal[
    "expecting_registry",
    "return_to_work_mom",
    "exclusive_pumper",
    "busy_multitask_mom",
    "general_breastfeeding",
]

TrustInsuranceLever = Literal[
    "none",
    "aeroflow_insurance_covered",
    "ibclc_clinician",
    "hospital_grade_claim",
    "award_reviews",
]

CompetitorProductLine = Literal[
    "wearable_flagship",
    "wearable_slim_discreet",
    "hospital_grade_portable",
    "nursing_bra_feeding_acc",
]


class AdRawRecord(BaseModel):
    ad_id: str
    brand: str
    days_active: int = 15
    variant_count: int = 1
    media_type: str = "video"
    media_url: str = ""
    headline: str = ""
    body_copy: str = ""
    cta_text: str = "Shop Now"
    visual_notes: str = ""
    landing_page_url: str = ""
    lp_hero_text: str = ""


class AdLLMJudgement(BaseModel):
    """Strict 16-Dimension Maternal Ad Intelligence Schema."""

    hook_archetype: HookArchetype
    creative_format: CreativeFormat
    offer_type: OfferType
    offer_strength: float = Field(ge=0.0, le=3.0)
    cta_intent: CTAIntent
    awareness_stage: AwarenessStage
    funnel_layer: FunnelLayer
    hook_specificity: int = Field(ge=0, le=3)
    credibility_score: int = Field(ge=0, le=3)
    claim_risk: ClaimRisk
    message_match: MessageMatch
    pain_point_cluster: PainPointCluster
    maternal_persona: MaternalPersona
    trust_insurance_lever: TrustInsuranceLever
    competitor_product_line: CompetitorProductLine
    action_recommendation: str = Field(max_length=140)


MOMCOZY_COUNTER_MAP: dict[str, str] = {
    "wearable_flagship": "Momcozy M9 Mobile Flow / S12 Pro",
    "wearable_slim_discreet": "Momcozy Air 1 / M5 Ultra-Light",
    "hospital_grade_portable": "Momcozy V1 Pro / V2 Hospital-Grade",
    "nursing_bra_feeding_acc": "Momcozy Jelly Strip Seamless Nursing Bra",
}


SYSTEM_RUBRIC_PROMPT = """You are a Principal DTC Maternal Growth & Medical Device Compliance Strategist for Momcozy.
Analyze the provided maternal/breast-pump ad creative (Headline, Copy, Visual Summary, CTA) AND its Landing Page Hero Snapshot.
Return ONLY valid JSON strictly matching the 16-field schema:

RUBRIC RULES:
1. message_match:
   - DEAD_LINK: LP hero indicates 404, error, or unavailable page.
   - BREAKS_INSURANCE_PATH: Ad promises $0/free insurance/FSA/Aeroflow coverage, but LP hero goes to a standard retail price Add-to-Cart page without visible insurance check above the fold.
   - BREAKS_OFFER: Ad promises a specific discount ($ off, % off, free bundle), but LP hero shows no matching promo or lands on a generic hub page.
   - BREAKS_PAIN_POINT: Ad hooks on a sharp functional feature (e.g., dual-motor, quiet 40dB) absent from the LP hero headline.
   - MATCHES: Ad promise, offer, and persona align tightly with LP hero H1 and conversion path.
2. claim_risk:
   - high_fda_medical_risk: Claims curing/preventing medical conditions like mastitis, guaranteed supply doubling, or unverified clinical cures.
   - moderate_exaggeration: Superlative claims without citation.
   - none: Safe compliant benefit & lifestyle framing.
3. action_recommendation:
   - If brand == 'Momcozy' and message_match != 'MATCHES': Write an immediate LP fix ticket for Momcozy CRO team (<=120 chars).
   - Otherwise: Write a sharp counter-attack or steal-worthy creative directive for Momcozy naming the counter product (M5/M9/Air 1/V2/Jelly Bra) (<=120 chars).
"""
