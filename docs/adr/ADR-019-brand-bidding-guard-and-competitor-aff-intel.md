---
title: ADR-019 Brand Bidding Guard and Competitor Affiliate Intelligence
doc_type: architecture
module: ad-growth
topic: brand-aff-intel
status: stable
created: 2026-12-16
updated: 2026-12-16
owner: self
source: human+ai
---

# ADR-019: Brand Bidding Guard, Zero-Trust Uncloaking, and Competitor Affiliate Intelligence

- Status: Accepted
- Decision: extend v4.8.0-brand-aff-intel with two decision-support intelligence engines: Momcozy Brand Guard for paid-SERP trademark defense and Competitor Aff for affiliate landscape/poaching analysis. The MCP catalog grows from exactly 51 to exactly 55 tools while preserving the eight-provider credential contract, embedded DuckDB single-writer model, Data Hub cost governance, three-role RBAC, and five-step frontend navigation.
- Consequences: operators can collect enforcement-grade evidence from CSV, deterministic replay, or explicitly budgeted live SERP scans; guests can inspect stored evidence and generate pure poaching briefs; network uncloaking is possible only after explicit opt-in and per-hop SSRF validation. Live evidence remains costed and attributable, while sample/replay modes cannot be mistaken for production SERP truth.

## Context

Momcozy brand-term paid search can be abused by affiliate redirect chains, copycat domains, coupon parasites, and lawful competitor conquesting. At the same time, competitor affiliate footprints across editorial sites, niche creators, comparison arbitrage, deal sites, Amazon attribution, YouTube, and Reddit determine which publishers are worth poaching. The v4.7 system already had cost-governed SERP/data acquisition, MCP RBAC, async job handoff, SKU economics, inventory gates, creative compliance review, and Trigger Hub aggregation, but it had no domain engine that converted those primitives into trademark-defense or affiliate-poaching decisions.

The original task brief treated SERP results as if paid placements were always available and proposed a commission floor that could recommend at least 5% commission even when contribution margin could not support it. Both are unsafe in production: organic rows are not paid-ad evidence, and a margin floor must be a gate rather than a cosmetic minimum.

## Decision details

1. **Paid evidence boundary**: provider clients normalize paid placements to `serp_item_type=paid` with position, title, description, display URL, ad URL, and advertiser domain. Organic rows are never represented as paid-ad evidence. `execute_routed_collection()` accepts backward-compatible `force_refresh` and `serp_result_type`; Brand Guard live scans force paid refresh so seven-day generic SERP cache entries cannot masquerade as fresh enforcement evidence.
2. **Zero-trust uncloaking**: static nested-URL unwrapping never uses the network. Network uncloaking requires explicit `allow_network=True`, uses at most eight hops, validates every candidate with `validate_public_http_url()` after trailing-dot hostname canonicalization, pins the actual TCP connection to the exact public IP accepted during DNS validation so DNS rebinding cannot swap in a private address after validation, preserves the origin host for TLS SNI/hostname verification, rejects compressed content before decoding, does not execute JavaScript, does not carry application cookies or provider keys, and stops honestly on private addresses, CGNAT/shared-address-space endpoints, IPv4-mapped metadata literals, metadata endpoints, loops, timeouts, non-HTML terminal responses, or excessive hops. The result distinguishes `static_innermost_unverified`, `network_partial_blocked`, and `network_observed_terminal` through `final_url_basis` so an unverified innermost static URL is not presented as an observed final landing page. The implementation uses the already-transitive `httpcore` package as a bounded direct dependency solely for the pinning transport; this coupling is an accepted, security-reviewed trade-off and introduces no additional runtime package beyond the existing httpx dependency tree.
3. **Affiliate-first verdict precedence**: detection of Impact, ShareASale, Awin, CJ, Rakuten, PartnerBoost, Linkbux, BrandReward, Refersion, Everflow, Levanta, Archer, Amazon Associates, Skimlinks, Sovrn, or generic UTM affiliate fingerprints anywhere in the chain takes precedence over official-domain whitelist treatment. This prevents a redirect chain that ends on `momcozy.com` from laundering affiliate attribution through the final landing page.
4. **Honest verdict taxonomy**: the engine distinguishes affiliate TM hijack, copycat/phishing, competitor TM infringement, coupon parasite arbitrage, legal competitor conquesting, official/authorized pass, and an additional human-review state for unattributed intercepts. Unknown domains are not force-classified as either official or competitor abuse.
5. **Margin floor as a hard gate**: EU commission math strips 19% VAT before refund-rate deduction, then subtracts the 20% net contribution floor and fan-discount cost. If raw commission capacity is below 5%, `margin_floor_passed=false` and the strategy must become `POACH_BY_HIGHER_AOV_AND_CONVERSION`; the system must not output a loss-making 5% commission merely because a floor constant exists. Outbidding is feasible only when safe capacity exceeds the competitor offer by at least two percentage points. Commission economics use each touchpoint's row-level market (`NA/US/CA` versus `EU/DE/GB/FR`), never the aggregate scan market; blank or unknown row markets are rejected rather than silently priced under the wrong tax regime.
6. **Inventory-aware SKU response**: Eufy defaults to M9, Elvie/Willow to AIR_1, Spectra/Medela to V2, and value-positioned alternatives to S12_PRO. When S12_PRO inventory is below 90%, the recommended SKU reroutes to M5 rather than recommending a stock-constrained hero product.
7. **API/MCP/RBAC boundary**: HTTP exposes summary, scan, uncloak, upload, reset, sample, evidence export, and poach-brief routes. Stored summaries and pure poaching briefs are guest-readable; scans, uploads, resets, and network uncloak are operator/admin. The four MCP tools bring the catalog to exactly 55. The two scan tools participate in async handoff; network uncloak dynamically escalates from guest to operator only when `allow_network=true`; competitor-aff summary downgrade is fail-closed and is guest-only for empty-CSV, non-refresh, finite zero-cost pure reads. A P0 compliance veto makes a poach plan `BLOCKED_COMPLIANCE_VETO`, empties both BD brief fields, and disables frontend copy for that blocked brief. Poach-planner text fields are character-capped, MCP poach batches are capped at 100 rows/256KB input plus a 1MB cumulative output budget, and `/mcp` enforces request-body, batch-count, serialized-response, per-principal RPC, and resource-intensive-tool rate limits so guest-accessible compute cannot amplify CSV input into service-exhausting output.
8. **Persistence and Trigger Hub**: latest-result snapshots are stored in dedicated DuckDB tables behind the existing `DB_WRITE_LOCK`. Trigger Hub reads only stored uploaded/live evidence, never sample/replay evidence, and collapses incidents into compact root-cause records instead of copying full redirect chains into the cross-domain hub.
9. **Frontend containment**: the five primary navigation links remain unchanged. Brand Guard lives under `02 诊断与对账`; Competitor Aff lives under `04 货盘与排期`. Evidence and poaching details use drawers, tables scroll inside their own containers, and the visual constitution remains no-gradient, no border-left accent pattern, and no new text below 12px. Scan status and `scan_errors` are first-class UI evidence. Blocked or failed scan responses hide replay/sample rows, competitor cards, signals, and watchlist decisions as non-evidence; completion toasts are reserved for `OK` and `PARTIAL_SUCCESS`.

## Non-goals

- No automatic contact with affiliates, publishers, Google/Bing, Amazon, or ad platforms.
- No autonomous ad-account writes, publishing, complaints, or legal notices.
- No execution of remote JavaScript or browser-like crawling during uncloaking.
- No ninth provider credential key and no bypass of Data Hub budgets, quotas, cache receipts, waterfall traces, or circuit breakers.
- No distributed queue, multi-writer DuckDB topology, or background production scan scheduler in v4.8.
- No real Litescrape/DataForSEO spend in smoke tests.

## Validation contract

`tests/test_step22_v48_brand_aff_intel.py` plus the split support suites `tests/test_step22_v48_provider_cost.py`, `tests/test_step22_v48_scan_integrity.py`, `tests/test_step22_v48_competitor_poaching.py`, `tests/test_step22_v48_boundary_security.py`, and `tests/test_step22_v48_uncloak_ssrf.py` cover affiliate fingerprint extraction, whitelist treatment, verdict taxonomy, direct/DNS/redirect-chain SSRF blocking, channel classification, Amazon/Levanta blitz detection, margin-floor and inventory rerouting, inline CSV bridging, exactly 55 annotated tools, async scan handoff, three-role RBAC, 10MB upload rejection, UTF-8-BOM evidence export, paid-row normalization, force-refresh cache isolation, waterfall connector pinning, Kander line budgets, Impeccable zero-new-warning constraints, and five-step navigation. Release evidence must also include full pytest, compileall, frontend `node --check`, Docker Compose config validation, secret scanning, and the desktop/tablet/mobile light/dark browser matrix for both new panels.
