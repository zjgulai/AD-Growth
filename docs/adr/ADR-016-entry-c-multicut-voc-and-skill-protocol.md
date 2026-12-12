---
title: ADR-016 Entry-C Multi-Cut VoC and Skill Protocol
doc_type: architecture
module: ad-growth
topic: live-radar
status: stable
created: 2026-12-13
updated: 2026-12-13
owner: self
source: human+ai
---

# ADR-016: Entry-C Live Radar, One-Shoot Multi-Cut, Competitor VoC, and Remote SKILL.md Protocol

- Status: Accepted
- Decision: implement v4.5 as four deterministic, read-only decision-support capabilities behind modular router/store/MCP boundaries. Keep external scanning cost, LLM inference cost, inventory rerouting, compliance vetoes, and machine-discovery authentication explicit.
- Consequences: the system can inspect competitor creative economics without implying free intelligence, transform one mother shoot into compliant duration/placement counter-packs, convert competitor negative reviews into inventory-safe VoC counter-attacks, and expose a remote agent protocol without leaking credentials or expanding the five-step navigation.

## Context

v4.4 established causal evidence and strategic arbitration, but competitor reconnaissance still lacked a cost-honest live loop. Creative teams also needed to know whether competitors reuse one mother shoot across 6s/15s/30s variants, and whether competitor 1-2 star reviews can be converted into safe counter-positioning. Distributed agents need a machine-readable SKILL.md contract, but exposing it without authentication or embedding secrets would violate the production zero-trust posture.

`app.py` was exactly at the Kander 1000-line ceiling. v4.5 therefore first extracts v4.0/v4.1 planning endpoints into `ad_growth/v4_planning_router.py`, then mounts `live_radar_router.py` without changing legacy URLs or RBAC semantics.

## Decision details

1. **Entry-C two-stage funnel**: `run_entry_c_two_stage_radar(store, *, competitor_domain_or_brand, market, provider, max_ads, persist_winners)` scans cheap metadata first. Only ads at or above the runtime evergreen threshold receive the expensive classification and landing-page deep-dive path. Short-lived ads remain explicit waste-avoided rows.
2. **Provider fallbacks and SSRF**: `scrapecreators` (`/v1/facebook/adLibrary/search/ads`) and `tikhub` (`/api/v1/tiktok/ads/search_ads`) are optional live providers with cursor/page pagination and NA/EU country mapping. Missing keys, explicit `provider="replay"`, or provider failure fall back to a deterministic multi-brand replay set marked `provider_used="deterministic_replay"`. Real outbound requests, winner media enrichment, and live landing-page retrieval pass through `validate_public_http_url` / `safe_fetch_bytes`; loopback, private IP, `.internal`, `.local`, and Tencent/cloud metadata targets are rejected.
3. **Transparent double cost receipt**: every radar response separates `data_api_calls` and `data_api_cost_usd` from `estimated_llm_tokens` and `estimated_llm_cost_usd`. Replay marks actual external cost as zero while preserving a production-equivalent estimate. `multimodal_waste_saved_pct` is computed from the share of scanned ads excluded from Stage 2.
4. **One-shoot multi-cut topology**: `analyze_multi_cut_topology` clusters same-brand sibling ads by shared `shoot_group_hint`, hook stem root, or 3-gram Jaccard at the runtime dedup threshold. It reports 6s/15s/30s duration coverage, 9:16/1:1/4:5 placement coverage, maximum survival days, and `multi_cut_leverage_ratio`.
5. **Three-duration production pack**: `build_one_shoot_three_cuts_pack` emits one-set camera/props/lighting instructions, including measurement props and no-shoot red lines. Cut A is a 6s pain bumper, Cut B a 15s scenario proof, and Cut C a 30s trust retargeting cut. Hooks are limited to 12 English words and two benefit points. Each cut passes the existing four P0 gates and the new competitor-trademark anti-disparagement rule.
6. **Competitor trademark safety**: `COMPETITOR_TRADEMARK_DISPARAGEMENT` blocks direct competitor-brand attacks such as garbage/trash/dangerous framing. Category-level pain comparison without competitor trademarks remains allowed.
7. **VoC mining and rerouting**: `parse_competitor_reviews_csv` accepts bilingual CSV headers, keeps `rating <= 2` or explicit negative complaints, redacts emails, phone numbers, and personal handles, and extracts concise verbatim evidence. Six failure clusters map to primary/fallback SKUs. If the primary SKU fails the inventory or margin gate, the pack records `inventory_rerouted=true` and the reason, then attaches three-duration scripts, Amazon 6-8s step 3/4 objection neutralizers, compliance verdicts, and a Testing 20% slot recommendation.
8. **Persistence boundary**: `live_radar_store.py` owns `entry_c_radar_runs` and `competitor_voc_snapshots` with `DB_WRITE_LOCK`; `storage.py` exposes thin compatibility methods only. Uploaded VoC replaces a singleton snapshot and reset returns the UI to the labeled built-in sample baseline.
9. **Remote SKILL.md protocol**: `/skills/momcozy-ad-growth/SKILL.md`, four workflow SOP documents, and `/api/v4/skill-manifest` expose the active preset, SKU inventory snapshot, NA/EU compliance boundaries, 43-tool MCP registry, and machine-mount instructions. Machine access uses only `X-Skill-Token` or `Authorization: Bearer <SKILL_DISCOVERY_TOKEN>` with constant-time comparison; query-string tokens are never accepted. Secret values are asserted out of Markdown and JSON output.
10. **RBAC and rate limits**: radar scanning, VoC upload, and VoC reset are operator/admin writes and heavy POSTs. Radar summary, VoC summary, skill manifest, and skill Markdown remain readable for guest sessions or valid machine-discovery credentials.
11. **Frontend containment**: `03 品类情报` receives two secondary segments for Entry-C radar/topology and competitor VoC. The `.nav-right` receives a non-`.nav-link` `SKILL.md` pill, so top-level navigation remains exactly five `.nav-link` buttons. New behavior lives in `static/live_radar.js`; new cards use 1px hairline surfaces and no gradients or thick colored side bars.
12. **MCP containment**: `live_radar_mcp_tools.py` registers exactly four tools: `run_entry_c_micro_cent_radar`, `build_one_shoot_three_cuts_production_pack`, `mine_competitor_negative_reviews_to_counter_pack`, and `export_agent_skill_md_bundle`, bringing the registry from 39 to exactly 43 tools.

## Non-goals

- No advertisement, budget, product listing, Amazon PDP, social post, or competitor-facing action is written automatically.
- Provider cost is an explicit receipt, not a billing guarantee; replay mode is labeled deterministic and zero-external-cost.
- VoC verbatim evidence is not a dataset of private identities. PII is redacted before persistence or display.
- SKILL.md mounting does not bypass normal user RBAC for product write endpoints.

## Validation contract

`tests/test_step19_v45_live_radar.py` covers cost separation, evergreen-only deep dives, SSRF rejection, duration topology clustering, compliant three-cut generation, competitor trademark veto, PII redaction, low-inventory SKU rerouting, bilingual VoC parsing, verbatim length constraints, persistence/reset fallback, provider response normalization and documented pagination contracts, SKILL.md authentication and zero-secret leakage, workflow 404 behavior, guest/operator RBAC, the 10MB CSV cap, exactly 43 MCP tools, Kander line budgets, five-step navigation, split frontend assets, and zero new gradient/`border-left` styling.
