---
title: ADR-015 Causal Incrementality Defense and Trigger Hub
doc_type: architecture
module: ad-growth
topic: causal-os
status: stable
created: 2026-12-13
updated: 2026-12-13
owner: self
source: human+ai
---

# ADR-015: geo-DiD Incrementality, Audience Defense, and Cross-Domain Trigger Hub

- Status: Accepted
- Decision: implement v4.4 as deterministic, read-only decision-support engines. Keep causal persistence in a small DuckDB submodule, mount HTTP endpoints through `APIRouter`, register MCP tools through a module-level registrar, and isolate frontend behavior in `static/causal_os.js`.
- Consequences: the system can reject attribution-inflated scaling, freeze stale audience packages, surface click-fraud/listing-hijack evidence, and arbitrate cross-domain conflicts without autonomous ad-account writes or uncontrolled growth of `app.py`, `storage.py`, and `mcp_server.py`.

## Context

v4.3 connected channel execution evidence, but platform-reported ROAS still overstated causal contribution, audience packages could silently go stale, click fraud appeared only as channel-local noise, and growth recommendations could conflict with inventory or margin constraints. Step D2 requires causal evidence and conflict arbitration while preserving the five-step Gallery shell, RBAC, CSV size limits, zero-gradient design, and Kander file-size ceilings.

## Decision details

1. **geo-DiD hard evidence gate**: `ad_growth/causal_incrementality.py` accepts bilingual geo-pair CSV columns, removes `holdout_contaminated` pairs, removes pairs whose pre-trend gap is at least 4pp, computes incremental revenue against control-region scaling, and reports spend-weighted platform ROAS separately from true `iROAS`.
2. **Honest confidence**: fewer than three valid pairs produce `honest_low_sample=true` and `confidence_pct=null`. No synthetic 95% confidence is emitted. Scaling is approved only when `N>=3`, `iROAS>=1.5`, confidence is at least 95%, and neither brand-keyword crowding-out nor organic cannibalization is detected.
3. **Cannibalization guards**: brand crowding-out requires all four brand metrics; organic cannibalization requires the paid/organic order divergence and weak total net-order growth. Either condition freezes scaling even when platform attribution looks strong.
4. **Hill marginal allocation**: Hill curves expose both average ROAS and analytic marginal ROAS. Reallocation keeps the regular budget total constant, never touches the 12% mobility reserve, caps every channel move at ±20%, and returns `auto_write_allowed=false`.
5. **T4 dual-track audience governance**: `ad_growth/audience_defense.py` keeps RFM operational scoring and LTV strategic value independent. Exclusion packs outrank positive packs. Effective reach uses the atomic formula `base + addon × incremental_rate - exclusion × overlap_rate`. Exclusion packs stale for at least four days trigger `P0_GLOBAL_EXCLUSION_BLOCK`; positive packs stale for at least four days trigger `P1_POSITIVE_PACK_FROZEN`.
6. **B7 traffic defense**: click fraud uses exactly three signatures: statistical CVR/click divergence, morning budget exhaustion, and 09:00-11:00 click concentration. Two or more hits produce `P0_CLICK_FRAUD_SUSPECTED`; one hit produces `P2_TRAFFIC_WATCH`. Any unauthorized third-party seller produces `P0_LISTING_HIJACK_ALERT`.
7. **Trigger Hub precedence**: `ad_growth/trigger_hub.py` scans nine subsystems, folds symptoms by root cause, sorts incidents by compliance, safety/tracking/defense, inventory/margin, then growth/causal optimization. Incidents preserve `folded_symptom_count`, source engines, evidence, and readonly recommended actions.
8. **Strategic conflict arbitration**: conflicts expose `conflict_id`, `conflict_type`, `sku_or_channel`, `side_a_growth_claim`, `side_b_constraint_claim`, `winning_rule`, and `arbitration_decision`. Inventory and margin constraints outrank growth claims; causal incrementality vetoes platform-attributed scaling.
9. **Modular persistence and API boundary**: `causal_store.py` owns singleton snapshot rows for causal and defense payloads. `causal_service.py` owns upload/fallback/orchestration logic. `causal_router.py` exposes Trigger Hub, causal summary/upload/reset/sample, and defense summary/upload/reset/sample endpoints. `app.py` only mounts the router.
10. **MCP containment**: `causal_mcp_tools.py` registers exactly four additional tools: `evaluate_geo_did_incrementality_csv`, `optimize_hill_marginal_roas_allocation`, `audit_t4_audience_freshness_and_click_fraud`, and `run_cross_domain_trigger_hub`. Total MCP surface moves from 35 to exactly 39 tools.
11. **Frontend containment**: the top navigation remains exactly five `.nav-link` buttons. `01 今日决策` receives three secondary segments; `02 诊断与对账` receives the T4/anti-fraud panel. `static/causal_os.js` is loaded before `cmdk.js`; tables remain inside horizontal overflow containers and zero-gradient CSS remains binding.

## Non-goals

- No budget, bid, audience, listing, legal, or platform write is executed automatically.
- Hill output is a decision-support allocation proposal, not a financial forecast.
- geo-DiD confidence is not fabricated under small samples; insufficient evidence blocks scaling.
- The Trigger Hub does not replace human incident command; it deduplicates and routes evidence for operator review.

## Validation contract

`tests/test_step18_v44_causal_os.py` covers contaminated/non-parallel geo-pair exclusion, attribution inflation, low-sample honesty, cannibalization locks, Hill budget invariants, T4 freshness and atomic deduplication, click-fraud/listing-hijack verdicts, Trigger Hub ordering/conflict schema, daily-patrol integration, RBAC and upload limits, exactly 39 MCP tools, five-step navigation, split frontend assets, zero-gradient CSS, and Kander file-size ceilings. Historical v4.1-v4.3 registry assertions are migrated to the current 39-tool/six-script contract while `test_step18` owns the new exact v4.4 requirements.
