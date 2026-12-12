---
title: ADR-014 Omnichannel PPC Creator SKU Degradation
doc_type: architecture
module: ad-growth
topic: omnichannel-decision-support
status: stable
created: 2026-12-12
updated: 2026-12-12
owner: self
source: human+ai
---

# ADR-014: Omnichannel Amazon PPC, Creator NetCVR Detox, and Honest SKU Degradation

- Status: Accepted
- Decision: keep Amazon PPC, TikTok/affiliate creator detox, and SKU health grading as deterministic Python decision-support engines. Persist only uploaded analysis snapshots in DuckDB, expose read-only summaries through FastAPI/MCP, and degrade honestly when required cost or inventory dimensions are missing.
- Consequences: operators get one consistent cross-channel prioritization surface without autonomous ad-account writes. Missing input data produces provisional velocity-only labels instead of fabricated margin or inventory precision.

## Context

v4.2 established content compliance, but growth decisions still lived in separate channel silos. Amazon search-term waste, organic-rank cannibalization, TikTok creator return fraud, coupon leakage, and SKU-level margin/inventory constraints affect the same budget allocation decision. The v4.3 requirement is not to automate account mutation; it is to make cross-channel evidence inspectable, bounded, reproducible, and safe under incomplete data.

## Decision details

1. **Amazon search-term routing**: `ad_growth/amazon_ppc.py` parses bilingual Amazon Search Term Reports, strips total rows, aggregates repeated rows by `(search_term.lower(), match_type.upper(), campaign_name)`, and routes each term into `HARVEST_EXACT`, `EXPAND_PHRASE_BROAD`, `NEGATIVE_EXACT_BAYES`, or `OBSERVE_HOLD`.
2. **Bayesian protection**: prior CVR is fixed at `0.03` with `kappa=20`. `posterior_cvr = (orders + kappa × prior_cvr) / (clicks + kappa)` and `posterior_acos = CPC / (posterior_cvr × AOV) × 100`. Reports younger than 14 days use `UNDER_14D_LOW_CONFIDENCE` and never emit aggressive negative-keyword actions.
3. **Brand dimensional accuracy**: brand defense uses `bid_max = AOV × CVR_brand × target_ACOS / 100`. For AOV `$200`, brand CVR `10%`, and target ACOS `25%`, the result is `$5.00`, not `$80`.
4. **A10 synergy**: a non-brand term in organic ranks 1–3 with actual ACOS above `target × 0.85` receives `TOP3_CANNIBALIZATION_DOWNSHIFT` and a bounded `-12%` step-down suggestion. TikTok external clicks use a `3.2x` planning weight. SKU inventory below 90% blocks external heating. All bid suggestions remain inside `[-15%, +15%]`, are seven-day read-only experiments, and expose a recovery line.
5. **Creator NetCVR detox**: `ad_growth/creator_affiliate.py` computes `NetCVR = CVR × (1 - RFR)`. EU GMV is divided by `1.19` before refund retention, gross profit, commission, flat fee, and Spark cost. Coupon leakage is flagged when `code_orders >= 10`, code orders exceed `max(utm_orders, 1) × 3`, and views are below 5000. Creators route into whitelist scaling, watch/hook optimization, or detox elimination. Whitelisted Spark budget suggestions are capped at `+10%` with a five-day rollback window.
6. **Compliance-first influencer briefs**: generated NA briefs keep `#MomcozyPartner #ad` visible. EU briefs keep localized advertising disclosure and GDPR portrait/secondary-usage authorization language. The creator-facing disclosure, direction, hooks, rights, and regulatory copy are screened through the existing four-gate compliance engine. `can_publish_auto` remains false.
7. **SKU health grading**: `ad_growth/sku_health.py` applies fixed weights: velocity 30, net margin 30, inventory 25, and reputation 15. Formal grades are `S>=82`, `A 68–81.9`, `B 52–67.9`, and `C<52`. Net margin below 5% or TikTok channel net margin below 20% yields `FORBID_PRICE_CUT_USE_GWP`.
8. **Honest degradation**: if COGS/gross-margin or inventory dimensions are missing, grading becomes `DEGRADED_VELOCITY_ONLY`. The output uses only `PROVISIONAL_V1/V2`, omits formal S/A/B/C grades, and leaves `net_margin_pct` null rather than filling it from runtime defaults.
9. **Persistence and access control**: `amazon_search_term_snapshots`, `creator_affiliate_snapshots`, and `sku_health_snapshots` store singleton JSON snapshots under `DB_WRITE_LOCK`. Upload/reset endpoints are operator/admin writes. Summary and brief generation remain guest-readable because they do not mutate state.
10. **API orchestration boundary**: shared upload parsing, snapshot persistence, fallback-source labelling, and summary assembly live in `ad_growth/omnichannel_service.py`. This is one small orchestration module beyond the original eight-file sketch because `app.py` is already near the 1000-physical-line delivery ceiling; the module prevents endpoint handlers from duplicating persistence and fallback logic.
11. **Frontend containment**: omnichannel panels live inside existing `02 诊断与对账` and `04 货盘与排期` secondary segments. The top navigation remains exactly five `.nav-link` buttons. New logic is isolated in `static/omnichannel.js`; Cmd+K indexes the new panels and upload actions.

## Non-goals

- No Amazon, TikTok Shop, affiliate platform, Spark Ads, or inventory system is written automatically.
- The health score is a priority-ordering aid, not a financial forecast.
- `geo-DiD`, Hill marginal ROAS allocation, audience-package expiry locks, click-fraud radar, and cross-domain arbitration remain Step D2 scope and are intentionally absent.

## Validation contract

`tests/test_step17_v43_omnichannel.py` covers high-AOV Bayesian protection, mature negative-keyword routing, under-14-day freezing, brand bid dimensional accuracy, A10 downshift, high-refund and coupon-leak detox, NA/EU compliant briefs, full S/A/B/C grading, honest degradation, RBAC/upload limits, exactly 35 MCP tools, and the five-step/split-frontend/zero-gradient contract.
