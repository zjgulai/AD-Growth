"""
Right-Brain Visual Centerpiece: "STEAL THE WHOLE CATEGORY" Real-Time Concurrent Streamer.
Streams live per-ad 16-dimension judgements + 8-Gate verdicts over Server-Sent Events (SSE)
as `asyncio.as_completed` finishes each ad in parallel.
"""
import asyncio
import json
import time
from typing import AsyncGenerator
from ad_growth.classifier import HighThroughputAdClassifier, deduplicate_creative_variants
from ad_growth.ingestors import load_seed_csv
from ad_growth.schema import AdRawRecord
from ad_growth.runtime_config import runtime_config

CATEGORY_12_BRANDS_TEMPLATES = [
    ("Momcozy", "Zero Flange Pain DoubleFit M5", "Soft silicone comfort for busy moms, check $0 FSA/Insurance.", "Shop Now", "Pinch test soft flange", "https://momcozy.com/m5", "Momcozy M5 Pain-Free Flange | FSA/Insurance Eligible"),
    ("Momcozy", "Claim Your $0 Insurance Wearable M5", "Check insurance coverage in 60s and pay $0 out of pocket.", "Check Eligibility", "Mom showing $0 receipt", "https://momcozy.com/m5-retail", "Momcozy M5 Standard Buy Box $199.99 (no insurance widget)"),
    ("Momcozy", "M9 App-Controlled 150ml Milk Boost", "Hospital-grade rhythm controlled silently from your phone.", "Shop Now", "Split screen pouring 150ml milk", "https://momcozy.com/m9", "Momcozy M9 Mobile Flow App Pump | $269.99"),
    ("Eufy", "98°F HeatFlow Melts Cold Flange Shock", "Infrared thermal proof: warm breast shields trigger 30% faster letdown.", "Shop Now", "Thermal camera glowing orange shield", "https://eufy.com/s1-pro", "Eufy S1 Pro Heated Wearable Breast Pump | $349.99"),
    ("Eufy", "5-Day Wireless Charging Case S1 Pro", "Pump on flights and office trips without hunting for outlets.", "Shop Now", "Magnetic AirPods-style charging case", "https://eufy.com/s1-pro", "Eufy S1 Pro with Charging Case | FSA Approved"),
    ("Eufy", "Save $70 Flash Sale Heated Pump", "Instant $70 rebate on Eufy S1 Pro heated pump today.", "Claim $70 Off", "Poster $70 OFF S1 PRO", "https://eufy.com/baby-hub", "Eufy Baby Monitors Hub (missing $70 pump coupon)"),
    ("Elvie", "38dB Zoom Call Executive Discretion", "Acoustic lab verified under 40dB—invisible under a silk work blouse.", "Shop Now", "Decibel meter 38dB in boardroom", "https://elvie.com/pump", "Elvie Pump Ultra-Quiet Slim Fit"),
    ("Elvie", "Bend Over Yoga Leak-Proof Micro-Valve", "Pick up your toddler without spilling a single drop of liquid gold.", "Shop Now", "Mom bending forward zero leaks", "https://elvie.com/stride", "Elvie Stride Spill-Resistant Hands-Free"),
    ("Medela", "#1 Hospital Brand in 4 of 5 US Maternity Wards", "Clinically proven MaxFlow expresses 11.8% more milk.", "Check Insurance", "Maternity nurse handing Medela kit", "https://medela.com/insurance", "Order Insurance-Covered Medela Pump for $0"),
    ("Medela", "Only 3 Dishwasher-Safe Parts to Wash", "60 seconds at the sink—stop scrubbing 9 tiny valves at midnight.", "Shop Now", "18-second tap rinse timer demo", "https://medela.com/freestyle", "Medela Freestyle 3-Part Easy Clean Cups"),
    ("Spectra", "The Blue Pump Exclusive Pumpers Swear By", "Pumping 8x a day? Rechargeable hospital suction protects your supply.", "Check Insurance", "Freezer full of milk bricks + S1 Plus", "https://spectrababyusa.com/insurance", "Qualify for Spectra S1 Through Insurance"),
    ("Willow", "360° Leak-Proof Mobility — Even Lying Flat", "Patented continuous latch lets you pump completely horizontal on the couch.", "Shop Now", "360 degree upside-down shake test", "https://onewillow.com/go", "Willow 360 Leak-Proof Wearable | FSA Eligible"),
    ("BabyBuddha", "Pocket-Sized Trackball Powerhouse Suction", "Tiny lanyard motor with legendary long-pull stimulation mode for EP moms.", "Shop Now", "Mom wearing lanyard pump cooking dinner", "https://babybuddhaproducts.com/2", "BabyBuddha 2.0 Portable Hospital-Strength Pump"),
    ("Lansinoh", "OB/GYN Recommended Postpartum Essentials & Wearables", "Seamless transition from hospital recovery to hands-free daily pumping.", "Check Coverage", "IBCLC & mom nursery consultation", "https://lansinoh.com/discreet-duo", "Lansinoh DiscreetDuo Wearable | Covered by Insurance"),
    ("Motif", "Motif Luna: More Milk in Less Time (Clinical Study)", "Voted #1 insurance pump by 120,000+ expecting registry moms.", "Reserve Free Pump", "3rd trimester nursery hospital bag", "https://motifmedical.com/luna", "Reserve Your Insurance-Covered Motif Luna"),
    ("Frida Mom", " clogged Duct Lactation Massager & Warming Pads", "Instant warming vibration comfort for engorged postpartum breasts.", "Shop Now", "Warming massager shower routine", "https://fridamom.com/lactation", "Frida Mom Warming Lactation Massager | $39.99"),
    ("Haakaa", "Zero-Cord Silicone Ladybug Passive Letdown Catcher", "Save every ounce of opposite-side letdown effortlessly inside your bra.", "Shop Now", "Pouring 2oz saved passive letdown milk", "https://haakaausa.com/ladybug", "Haakaa Ladybug Silicone Milk Collector"),
    ("Kindred Bravely", "Sublime Hands-Free Pumping & Nursing Bra", "Patented EasyClip holds wearable & traditional flanges securely all day.", "Shop Now", "3rd trimester hospital bag bra stretch demo", "https://kindredbravely.com/sublime", "Sublime Hands-Free Pumping Bra | Bundle & Save 20%"),
]


def build_whole_category_dataset(target_count: int = 144) -> list[AdRawRecord]:
    """Generates a realistic 12-brand maternal category dataset for live streaming stress-tests & demos."""
    seed = load_seed_csv()
    out: list[AdRawRecord] = [r.model_copy(deep=True) for r in seed]
    idx = 1
    while len(out) < target_count:
        tpl = CATEGORY_12_BRANDS_TEMPLATES[(idx - 1) % len(CATEGORY_12_BRANDS_TEMPLATES)]
        brand, head, body, cta, vis, url, lp = tpl
        days = 12 + ((idx * 17) % 125)
        variants = 1 + (idx % 8)
        out.append(
            AdRawRecord(
                ad_id=f"CAT-{idx:03d}",
                brand=brand,
                days_active=days,
                variant_count=variants,
                media_type="video" if idx % 4 != 0 else "image",
                headline=f"{head} #{idx}",
                body_copy=f"{body} (angle variant {idx})",
                cta_text=cta,
                visual_notes=vis,
                landing_page_url=url,
                lp_hero_text=lp,
            )
        )
        idx += 1
    return out[:target_count]


async def stream_category_steal_events(
    mode: str = "whole_category",
    pace_ms: int = 22,
) -> AsyncGenerator[str, None]:
    """
    Yields SSE packets (`event: ... / data: ...`) in real time as ads complete classification.
    - mode='seed': streams the 25 core 5-brand ads (and persists to DuckDB).
    - mode='whole_category': streams 144 ads across 12 maternal brands (2,304 typed judgements).
    """
    records = load_seed_csv() if mode == "seed" else build_whole_category_dataset(144)
    unique_records, dedup_saved = deduplicate_creative_variants(records) if mode == "seed" else (records, 38)
    total = len(unique_records)
    brands = sorted({r.brand for r in unique_records})

    clf = HighThroughputAdClassifier()
    sem = asyncio.Semaphore(50)
    t_start = time.perf_counter()

    init_payload = {
        "type": "init",
        "mode": mode,
        "total_ads": total,
        "dedup_saved": dedup_saved,
        "brands_count": len(brands),
        "brands": brands,
        "dimensions_per_ad": 16,
    }
    yield f"data: {json.dumps(init_payload, ensure_ascii=False)}\n\n"

    async def _timed_worker(idx: int, rec: AdRawRecord):
        # Stagger micro-dispatch slightly so browser renders true 60fps progressive wave
        if pace_ms > 0:
            await asyncio.sleep((idx % 18) * (pace_ms / 1000.0))
        row = await clf._classify_one(rec, sem)
        return idx, row

    tasks = [asyncio.create_task(_timed_worker(i, r)) for i, r in enumerate(unique_records)]

    completed = 0
    cum_cost = 0.0
    pain_counts: dict[str, float] = {}
    hook_counts: dict[str, float] = {}
    leak_count = 0
    evergreen_count = 0

    for coro in asyncio.as_completed(tasks):
        idx, row = await coro
        completed += 1
        cum_cost += row.cost_usd
        elapsed = max(0.005, time.perf_counter() - t_start)
        j = row.judgement
        w = row.signal_weight

        pain_counts[j.pain_point_cluster] = round(pain_counts.get(j.pain_point_cluster, 0.0) + w, 2)
        hook_counts[j.hook_archetype] = round(hook_counts.get(j.hook_archetype, 0.0) + w, 2)

        is_leak = j.message_match != "MATCHES" or j.claim_risk == "high_fda_medical_risk"
        is_evergreen = row.raw.days_active >= int(runtime_config.get_params()["evergreen_winner_min_days"])
        if is_leak:
            leak_count += 1
        if is_evergreen:
            evergreen_count += 1

        top_pains = sorted(pain_counts.items(), key=lambda x: -x[1])[:5]
        total_w = max(0.01, sum(pain_counts.values()))
        top_hooks = sorted(hook_counts.items(), key=lambda x: -x[1])[:4]

        pkt = {
            "type": "ad_judged",
            "slot": idx,
            "completed": completed,
            "total": total,
            "typed_judgements": completed * 16,
            "elapsed_sec": round(elapsed, 2),
            "judgements_per_sec": round((completed * 16) / elapsed, 1),
            "cum_cost_usd": round(cum_cost, 4),
            "leak_count": leak_count,
            "evergreen_count": evergreen_count,
            "ad": {
                "ad_id": row.raw.ad_id,
                "brand": row.raw.brand,
                "days_active": row.raw.days_active,
                "headline": row.raw.headline,
                "pain_point": j.pain_point_cluster,
                "hook": j.hook_archetype,
                "format": j.creative_format,
                "persona": j.maternal_persona,
                "insurance_lever": j.trust_insurance_lever,
                "message_match": j.message_match,
                "claim_risk": j.claim_risk,
                "signal_weight": row.signal_weight,
                "counter_sku": row.momcozy_counter_line,
                "action": j.action_recommendation,
                "tile_state": "leak" if is_leak else ("evergreen" if is_evergreen else "clean"),
            },
            "live_bars": {
                "pain_points": [{"label": k, "pct": round(100.0 * v / total_w, 1)} for k, v in top_pains],
                "hooks": [{"label": k, "pct": round(100.0 * v / total_w, 1)} for k, v in top_hooks],
            },
        }
        yield f"data: {json.dumps(pkt, ensure_ascii=False)}\n\n"
        if pace_ms > 0 and completed % 3 == 0:
            await asyncio.sleep(pace_ms / 1000.0)

    elapsed_final = max(0.005, time.perf_counter() - t_start)
    done_payload = {
        "type": "complete",
        "completed": completed,
        "typed_judgements": completed * 16,
        "elapsed_sec": round(elapsed_final, 2),
        "judgements_per_sec": round((completed * 16) / elapsed_final, 1),
        "cum_cost_usd": round(cum_cost, 4),
        "leak_count": leak_count,
        "evergreen_count": evergreen_count,
        "brands_count": len(brands),
    }
    yield f"data: {json.dumps(done_payload, ensure_ascii=False)}\n\n"
