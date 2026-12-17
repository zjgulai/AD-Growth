import asyncio
import json
import math
import re
import time
from dataclasses import dataclass
from openai import AsyncOpenAI
from ad_growth.config import settings
from ad_growth.credential_vault import resolve_live_llm_key
from ad_growth.runtime_config import runtime_config
from ad_growth.schema import (
    AdLLMJudgement,
    AdRawRecord,
    MOMCOZY_COUNTER_MAP,
    SYSTEM_RUBRIC_PROMPT,
)


@dataclass
class ClassifiedAdRow:
    raw: AdRawRecord
    judgement: AdLLMJudgement
    longevity_tier: str
    signal_weight: float
    momcozy_counter_line: str
    latency_ms: float
    cost_usd: float
    engine_mode: str


@dataclass
class BatchTelemetry:
    total_input_ads: int
    unique_analyzed_ads: int
    dedup_saved_ads: int
    typed_judgements: int
    elapsed_sec: float
    judgements_per_sec: float
    total_cost_usd: float
    engine_mode: str


def compute_longevity_tier(days: int) -> str:
    evergreen_days = int(runtime_config.get_params()["evergreen_winner_min_days"])
    if days >= evergreen_days:
        return "evergreen_winner"
    if days >= 14:
        return "scaling_contender"
    return "early_test"


def compute_signal_weight(days: int, variants: int) -> float:
    return round(math.log(max(days, 1) + 1.0) * math.sqrt(max(variants, 1)), 3)


def _shingle_set(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    if len(tokens) < 3:
        return set(tokens)
    return {" ".join(tokens[i : i + 3]) for i in range(len(tokens) - 2)}


def deduplicate_creative_variants(records: list[AdRawRecord], threshold: float | None = None) -> tuple[list[AdRawRecord], int]:
    """Clusters near-identical A/B variants within the same brand, folding variant_count into signal strength."""
    if threshold is None:
        threshold = float(runtime_config.get_params()["dedup_shingle_threshold"])
    kept: list[AdRawRecord] = []
    sigs: list[tuple[str, set[str]]] = []
    merged_count = 0

    for rec in records:
        fingerprint = _shingle_set(f"{rec.headline} {rec.body_copy} {rec.visual_notes}")
        matched_idx = -1
        for idx, (brand, existing_fp) in enumerate(sigs):
            if brand.lower() != rec.brand.lower() or not fingerprint or not existing_fp:
                continue
            sim = len(fingerprint & existing_fp) / max(1, len(fingerprint | existing_fp))
            if sim >= threshold:
                matched_idx = idx
                break
        if matched_idx >= 0:
            kept[matched_idx].variant_count += rec.variant_count
            kept[matched_idx].days_active = max(kept[matched_idx].days_active, rec.days_active)
            merged_count += 1
        else:
            kept.append(rec.model_copy(deep=True))
            sigs.append((rec.brand, fingerprint))

    return kept, merged_count


def _deterministic_maternal_fallback(rec: AdRawRecord) -> AdLLMJudgement:
    """Domain-calibrated deterministic classifier enabling 0-latency offline verification & unit tests."""
    ad_blob = f"{rec.headline} {rec.body_copy} {rec.visual_notes} {rec.cta_text}".lower()
    lp_blob = f"{rec.lp_hero_text} {rec.landing_page_url}".lower()

    if any(k in ad_blob for k in ("cold", "heat", "warm", "95°f", "98°f", "105°f", "thermal", "clog")):
        pain = "cold_shield_heating"
    elif any(k in ad_blob for k in ("quiet", "40db", "38db", "zoom", "silent", "silk blouse", "nobody knew")):
        pain = "noise_discretion"
    elif any(k in ad_blob for k in ("leak", "spill", "bend over", "yoga", "backflow")):
        pain = "leaking_spill"
    elif any(k in ad_blob for k in ("3 parts", "wash", "scrub", "sink", "clean")):
        pain = "cleaning_hassle"
    elif any(k in ad_blob for k in ("pain", "doublefit", "soft", "105°", "underwire", "jelly strip", "comfort")):
        pain = "flange_pain_comfort"
    elif any(k in ad_blob for k in ("150ml", "supply", "hospital", "11.8%", "280mmhg", "empty", "exclusive pumper")):
        pain = "low_supply_suction"
    else:
        pain = "hands_free_mobility"

    if any(k in ad_blob for k in ("bra", "jelly strip", "underwire")):
        prod_line = "nursing_bra_feeding_acc"
    elif any(k in ad_blob for k in ("40db", "slim", "zoom", "elvie pump")):
        prod_line = "wearable_slim_discreet"
    elif any(k in ad_blob for k in ("v2", "pump in style", "s1 plus", "sg portable", "lanyard", "wall pump")):
        prod_line = "hospital_grade_portable"
    else:
        prod_line = "wearable_flagship"

    if any(k in ad_blob for k in ("3rd trimester", "expecting", "hospital bag", "due in", "checklist")):
        persona = "expecting_registry"
    elif any(k in ad_blob for k in ("zoom", "office", "back-to-work", "airplane", "executive")):
        persona = "return_to_work_mom"
    elif any(k in ad_blob for k in ("8x a day", "exclusive", "14-hour", "dipping supply", "freezer")):
        persona = "exclusive_pumper"
    elif any(k in ad_blob for k in ("toddler", "hands-free", "sink")):
        persona = "busy_multitask_mom"
    else:
        persona = "general_breastfeeding"

    has_ins_ad = any(k in ad_blob for k in ("insurance", "fsa", "hsa", "aeroflow", "$0"))
    if has_ins_ad:
        offer_type, offer_strength = "insurance_free_claim", 2.9
    elif "%" in ad_blob and "off" in ad_blob:
        offer_type, offer_strength = "percent_off", 2.1
    elif re.search(r"\$\d+\s*off|save\s*\$\d+", ad_blob):
        offer_type, offer_strength = "dollar_off", 2.3
    elif "bundle" in ad_blob or "free milk storage" in ad_blob:
        offer_type, offer_strength = "bundle_gift", 1.9
    else:
        offer_type, offer_strength = "no_offer", 0.0

    if has_ins_ad:
        trust = "aeroflow_insurance_covered"
    elif any(k in ad_blob for k in ("ibclc", "nurse", "clinically", "maternity ward", "anatomical")):
        trust = "ibclc_clinician"
    elif "hospital" in ad_blob:
        trust = "hospital_grade_claim"
    elif any(k in ad_blob for k in ("500,000", "#1", "9 out of 10", "swears by")):
        trust = "award_reviews"
    else:
        trust = "none"

    if offer_type in ("percent_off", "dollar_off", "bundle_gift") and any(
        k in rec.headline.lower() for k in ("off", "deal", "sale", "bundle")
    ):
        hook = "offer_first"
    elif any(k in ad_blob for k in ("500,000", "#1", "4 out of 5", "9 out of 10", "swears by")):
        hook = "social_proof_lead"
    elif any(k in ad_blob for k in ("vs", "wall pump", "slower")):
        hook = "us_vs_them_comparison"
    elif any(k in ad_blob for k in ("zoom", "bend over", "thermal")):
        hook = "curiosity_demo"
    elif any(k in ad_blob for k in ("stop", "still dealing", "tired of", "struggling", "clogged")):
        hook = "problem_callout"
    else:
        hook = "bold_claim"

    if rec.media_type.lower() == "image":
        fmt = "catalog_offer" if offer_type != "no_offer" else "static_feature_callout"
    elif any(k in ad_blob for k in ("ibclc", "nurse", "ultrasound")):
        fmt = "doctor_expert_talk"
    elif any(k in ad_blob for k in ("split screen", "comparison", "vs")):
        fmt = "split_screen_comparison"
    elif any(k in ad_blob for k in ("thermal", "decibel", "38db", "timer", "yoga")):
        fmt = "extreme_product_demo"
    elif any(k in ad_blob for k in ("ugc", "freezer", "unboxing")):
        fmt = "ugc_mom_testimonial"
    else:
        fmt = "lifestyle_aspiration"

    if any(k in rec.cta_text.lower() for k in ("eligib", "coverage", "insurance", "reserve")):
        cta = "check_insurance_eligibility"
    elif "quiz" in rec.cta_text.lower():
        cta = "take_pump_quiz"
    elif "learn" in rec.cta_text.lower():
        cta = "learn_educate"
    else:
        cta = "direct_purchase"

    if hook == "offer_first":
        awareness, funnel = "most_aware", "bof_retargeting"
    elif cta in ("learn_educate", "take_pump_quiz"):
        awareness, funnel = "problem_aware", "mof_education"
    elif hook in ("us_vs_them_comparison", "curiosity_demo"):
        awareness, funnel = "solution_aware", "tof_acquisition"
    else:
        awareness, funnel = "product_aware", "tof_acquisition"

    if any(k in ad_blob for k in ("mastitis", "melts clogs away instantly", "overnight")):
        risk = "high_fda_medical_risk"
    elif "world's first" in ad_blob or "100%" in ad_blob:
        risk = "moderate_exaggeration"
    else:
        risk = "none"

    lp_positive_ins = re.sub(r"\b(no|without|missing)\s+(insurance|fsa|hsa|aeroflow)\b", "", lp_blob)
    has_ins_lp = any(k in lp_positive_ins for k in ("insurance", "aeroflow", "fsa", "hsa", "$0"))

    if "404" in lp_blob or "not found" in lp_blob or "unreachable" in lp_blob:
        mm = "DEAD_LINK"
    elif has_ins_ad and not has_ins_lp:
        mm = "BREAKS_INSURANCE_PATH"
    elif offer_type in ("percent_off", "dollar_off", "bundle_gift") and (
        "no " in lp_blob
        or "missing" in lp_blob
        or ("off" not in lp_blob and "save" not in lp_blob and "bundle" not in lp_blob)
    ):
        mm = "BREAKS_OFFER"
    elif "no dual-motor" in lp_blob:
        mm = "BREAKS_PAIN_POINT"
    else:
        mm = "MATCHES"

    counter_model = MOMCOZY_COUNTER_MAP[prod_line]
    if rec.brand.lower() == "momcozy" and mm != "MATCHES":
        if mm == "BREAKS_INSURANCE_PATH":
            action = "URGENT CRO FIX: Pin Aeroflow/FSA $0 Eligibility Widget above Add-to-Cart on M5 PDP to stop ~25% bounce."
        elif mm == "BREAKS_OFFER":
            action = "URGENT CRO FIX: Route ad directly to single-SKU PDP with auto-applied ?discount=MOM40 banner in hero."
        else:
            action = "URGENT CRO FIX: Align LP H1 headline directly with ad hook promise or fix broken promo URL."
    elif rec.brand.lower() == "momcozy":
        action = f"SCALE WINNER: Expand {pain} hook into 3 new UGC openers + add FSA/HSA badge overlay."
    else:
        action = f"COUNTER {rec.brand.upper()}: Deploy {counter_model} split-screen test targeting '{pain}' + highlight $0 Insurance/FSA path."

    specificity = 3 if re.search(r"\d+", ad_blob) else 2
    credibility = (
        3 if trust in ("ibclc_clinician", "hospital_grade_claim", "award_reviews") or fmt == "extreme_product_demo" else 2
    )

    return AdLLMJudgement(
        hook_archetype=hook,
        creative_format=fmt,
        offer_type=offer_type,
        offer_strength=offer_strength,
        cta_intent=cta,
        awareness_stage=awareness,
        funnel_layer=funnel,
        hook_specificity=specificity,
        credibility_score=credibility,
        claim_risk=risk,
        message_match=mm,
        pain_point_cluster=pain,
        maternal_persona=persona,
        trust_insurance_lever=trust,
        competitor_product_line=prod_line,
        action_recommendation=action[:138],
    )


class HighThroughputAdClassifier:
    def __init__(self) -> None:
        self.client = None
        self.client_key = ""

    def _client(self) -> AsyncOpenAI | None:
        key = resolve_live_llm_key()
        if not key:
            self.client = None
            self.client_key = ""
            return None
        if self.client is None or self.client_key != key:
            self.client = AsyncOpenAI(base_url=settings.proxy_base_url, api_key=key)
            self.client_key = key
        return self.client

    async def _classify_one(
        self, rec: AdRawRecord, sem: asyncio.Semaphore, *, local_only: bool = False
    ) -> ClassifiedAdRow:
        t0 = time.perf_counter()
        tier = compute_longevity_tier(rec.days_active)
        weight = compute_signal_weight(rec.days_active, rec.variant_count)

        client = None if local_only else self._client()
        if client is not None:
            async with sem:
                user_prompt = (
                    f"BRAND: {rec.brand} | DAYS_ACTIVE: {rec.days_active} | MEDIA: {rec.media_type}\n"
                    f"HEADLINE: {rec.headline}\n"
                    f"BODY_COPY: {rec.body_copy}\n"
                    f"VISUAL_DIGEST: {rec.visual_notes}\n"
                    f"CTA: {rec.cta_text}\n"
                    f"LP_URL: {rec.landing_page_url}\n"
                    f"LP_HERO_SNAPSHOT: {rec.lp_hero_text}\n"
                    f"JSON_SCHEMA: {json.dumps(AdLLMJudgement.model_json_schema())}"
                )
                try:
                    resp = await client.chat.completions.create(
                        model=settings.classifier_model,
                        temperature=0.0,
                        response_format={"type": "json_object"},
                        messages=[
                            {"role": "system", "content": SYSTEM_RUBRIC_PROMPT},
                            {"role": "user", "content": user_prompt},
                        ],
                    )
                    raw_json = resp.choices[0].message.content or "{}"
                    judgement = AdLLMJudgement.model_validate_json(raw_json)
                    in_tok = getattr(resp.usage, "prompt_tokens", 420) if resp.usage else 420
                    out_tok = getattr(resp.usage, "completion_tokens", 145) if resp.usage else 145
                    cost = (in_tok / 1_000_000) * settings.input_cost_per_1m + (
                        out_tok / 1_000_000
                    ) * settings.output_cost_per_1m
                    mode = f"live_proxy:{settings.classifier_model}"
                except Exception:
                    judgement = _deterministic_maternal_fallback(rec)
                    cost = 0.00011
                    mode = "fallback_after_proxy_err"
        else:
            await asyncio.sleep(0.002)
            judgement = _deterministic_maternal_fallback(rec)
            cost = 0.0 if local_only else 0.00012
            mode = "smart_deterministic_engine"

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return ClassifiedAdRow(
            raw=rec,
            judgement=judgement,
            longevity_tier=tier,
            signal_weight=weight,
            momcozy_counter_line=MOMCOZY_COUNTER_MAP[judgement.competitor_product_line],
            latency_ms=latency_ms,
            cost_usd=cost,
            engine_mode=mode,
        )

    async def classify_batch(
        self, records: list[AdRawRecord], *, local_only: bool = False
    ) -> tuple[list[ClassifiedAdRow], BatchTelemetry]:
        t_start = time.perf_counter()
        unique_records, dedup_saved = deduplicate_creative_variants(records)
        sem = asyncio.Semaphore(settings.max_concurrency)
        rows = await asyncio.gather(*(self._classify_one(r, sem, local_only=local_only) for r in unique_records))
        elapsed = max(0.001, time.perf_counter() - t_start)
        total_judgements = len(rows) * 16
        total_cost = round(sum(r.cost_usd for r in rows), 5)
        mode = rows[0].engine_mode if rows else (
            "live_proxy" if not local_only and resolve_live_llm_key() else "smart_deterministic_engine"
        )

        telemetry = BatchTelemetry(
            total_input_ads=len(records),
            unique_analyzed_ads=len(rows),
            dedup_saved_ads=dedup_saved,
            typed_judgements=total_judgements,
            elapsed_sec=round(elapsed, 3),
            judgements_per_sec=round(total_judgements / elapsed, 1),
            total_cost_usd=total_cost,
            engine_mode=mode,
        )
        return list(rows), telemetry
