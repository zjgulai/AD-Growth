---
title: ADR-017 Executable Data Router and Tools Navigator
doc_type: architecture
module: ad-growth
topic: data-hub
status: stable
created: 2026-12-13
updated: 2026-12-13
owner: self
source: human+ai
---

# ADR-017: Executable Data Router, Pool-Level Quotas, Price-Trap Warnings, and the /tools Navigator

- Status: Accepted
- Decision: implement v4.6 as a cost-honest executable data router. One catalog of measured connector prices drives one engine with cache-first replay, hard budget circuit breakers, pool-level free-quota accounting, waterfall fallback, and a social VoC direct feed — exposed identically through the web UI, REST API, and MCP tools.
- Consequences: the same routing brain that powers the autonomous agent also powers the human operator console, eliminating the two-skins divergence risk. Every cent of third-party spend is a receipt, free Monid SFT quota is consumed from shared pools rather than per-endpoint illusions, and price traps surface as warnings before execution instead of invoice surprises.

## Context

v4.5 embedded ScrapeCreators/TikHub adapters directly inside `live_radar.py` (exactly at its 390-line ceiling) with zero caching, zero quota tracking, and zero circuit breaking. Meanwhile Monid's SFT (Social-Feeds-Transcripts) free tier is real but treacherous: the 50/hour + 200/day allowance is a **six-platform shared pool** (YouTube, TikTok, Instagram, Reddit, X, LinkedIn) plus a 300/day global cap — not per-endpoint quota. Hosted crawler pricing shifted underneath older research: crawl4ai became the cheapest meta-ads ($0.00056) and SERP ($0.00043) route, mrscraper markdown ($0.001) undercut context.dev ($0.002), and some connectors carry 324x price-trap multipliers versus their cheapest alternatives. Monid's CLI exposes no request-level `--max-cost` flag, so the hard circuit breaker must live in our own router, with workspace budget/run caps as defense-in-depth only.

`git` reality also constrained the rollout: `main` remained at v4.3 while v4.4/v4.5 lived only on task branches, so v4.6 had to branch from `task/v45-live-radar` explicitly to avoid silently discarding two versions of work.

## Decision details

1. **Provider client extraction**: `ad_growth/provider_clients.py` owns the ScrapeCreators/TikHub fetchers and normalizers plus the `monid_run_and_wait` client (POST `/v1/run` with `{provider, endpoint, input:{body}}`, Bearer + `X-Monid-Client` headers, terminal statuses COMPLETED/FAILED/BLOCKED/STOPPED/TIME_OUT). `live_radar.py` re-exports the moved symbols so the v4.5 test suite and its `safe_fetch_bytes` monkeypatch seam keep passing unchanged.
2. **Measured-price catalog**: `data_catalog.py` encodes 43 connectors across 7 scenarios with per-call pricing model (PER_CALL/PER_RESULT/PER_UNIT_MATRIX and friends), quota pool assignment, access path (monid_gateway/direct_key/builtin-free), waterfall rank, latency, anti-burn notes, and trap flags. The three-strategy cost calculator contrasts waterfall routing (~$0.58) against traditional SaaS (~$396) for the reference weekly workload — a ~99.9% savings ratio — and the price-trap example multiplier of ~324x is computed, not hardcoded.
3. **Pool-level quota ledger**: `data_hub_store.py` owns `data_hub_policy`, `data_hub_quota_ledger`, and `data_hub_md_cache` behind `DB_WRITE_LOCK`, plus SHA-256-addressed markdown blobs under `data/md_cache/` with a 7-day TTL sweep. Quota is decremented per shared pool (`sft_social` hourly 50 / daily 200, `sft_global` daily 300), so one YouTube run plus one Reddit run consumes exactly 2 units of the same pool — never per-endpoint bookkeeping.
4. **Executable router semantics**: `data_router.py` implements discover/inspect/run. Cache hits return at zero cost without touching quota. 4xx/5xx responses and empty results cost nothing and consume no quota; 404 is classified `NO_DATA_TARGET_UNAVAILABLE` (private/deleted/no-caption target) and never triggers waterfall demotion. When the shared pool is exhausted the router returns `BLOCKED_MAX_COST_ZERO_QUOTA_REACHED` rather than silently downgrading to a paid wallet. SFT timeouts are bounded at >= 20 s because free-tier social scraping is genuinely slow.
5. **Hard circuit breaker**: `max_cost_zero_lock`, per-run cap, and daily workspace cap persist in `data_hub_policy` and are enforced before any paid call, since Monid cannot enforce them request-side. Inspect verdicts distinguish `ALLOW_FREE` from `WARN_PRICE_TRAP` (with multiplier) so humans and agents see the trap before committing.
6. **Social VoC adapter contract**: `normalize_social_voc_rows` maps YouTube/Reddit content into the canonical review rows consumed by the new public `voc_miner.parse_competitor_reviews_rows(rows, channel)` entry point. Everything downstream — `_redact_pii`, negative filtering, `_cluster`, `_select_sku`, the three-cut pack, Amazon persuasion chain, and compliance gates — is reused verbatim with zero rewrites.
7. **API/MCP containment**: `data_hub_router.py` exposes credentials plus catalog/calculate-cost/inspect/policy/run/social-voc-ingest/purge-cache under `/api/v4/`; credential writes/verifies and policy mutation are admin-only, execution endpoints operator/admin, both enforced through the existing startswith tuple semantics in `security.py`. `data_hub_mcp_tools.py` registers exactly five tools, bringing the registry from 43 to exactly 48. `skill_protocol` advertises the v4.6 contract.
8. **Frontend containment**: the 05 view is split into two sub-panels (`参数与预设` / `数据源路由与密钥保险箱`) behind `sub05-panel-params`/`sub05-panel-datahub` mount points; the datahub panel markup is rendered by `static/data_hub.js` into its mount point so `index.html` stays under the 1000-line budget. `/tools` is an independent navigator page (`tools.html`/`tools.js`) with filtering, three-strategy cost comparison, an Inspect & credential drawer, copyable integration snippets, EU fanout estimation, and Light/Dark sync via the shared `ad_growth_theme` key. The `/tools` route needs zero new auth code because the middleware already covers the prefix. Cmd+K gains data-hub/tools commands, and `param:`/`preset:` actions explicitly re-activate the params sub-panel first — a regression guard against the 05 restructuring.
9. **Version-locked assertion maintenance**: historical suites asserting exact tool counts (43) and exact external-script counts (7) are updated to 48 and 8 respectively, consistent with how every prior version bump maintained them. The `index.html` < 1000-line budget is an engineering guardrail and is honored by construction rather than relaxed.

## Non-goals

- No automatic paid fallback when free pools are exhausted — silence would be a billing decision, and billing decisions belong to humans.
- No request-level cost enforcement inside Monid itself; the workspace-level budget/run caps configured in the Monid dashboard are a second line of defense, not the primary one.
- The catalog is a measured-price snapshot, not a billing guarantee; prices carry `as_of` metadata and trap multipliers are recomputed live.
- `/tools` was initially scoped as a navigator rather than a credential store. That constraint is explicitly superseded by the zero-trust vault amendment below; plaintext keys remain forbidden everywhere.

## Amendment: zero-trust Web Credential Vault (2026-12-13)

The original env-only credential boundary is superseded. v4.6 now includes `credential_vault.py`: eight provider keys are encrypted before DuckDB persistence with the specified `enc:v1:<nonce>:<ciphertext>:<hmac>` envelope, resolved at runtime as `web_vault > env > empty`, and exposed only through zero-echo status metadata. Admin receives at most a last-four mask; Operator/Guest receive no secret material or mask. Verify probes are hard-pinned to official provider domains and never accept a user-supplied URL. Clearing a vault row immediately restores env fallback. `PROXY_API_KEY` participates through hot-reloading classifier/multimodal clients without exposing plaintext.

The `/tools` drawer and the 05 vault panel are therefore legitimate credential configuration surfaces, but only as write-only Admin controls. This does not weaken the non-goal against automatic paid fallback or plaintext persistence.

## Validation contract

`tests/test_step20_v46_data_hub.py` covers encrypted-at-rest vault storage, MAC tamper rejection, hot-reload priority and env fallback, zero-echo role masking, admin-only credential RBAC, pinned verify domains, cache-first zero-cost replay, hard circuit-breaker semantics, EU fanout cost multiplication, TTL purge, shared-pool quota accounting, the social VoC closed loop, SSRF and secret-leakage guards, exactly 48 MCP tools, the provider-client extraction regression, Kander line budgets, five-step navigation, the split-JS contract, and zero-gradient/zero-`border-left`/>=12px styling. Release evidence must cite the final full-suite count and browser matrix rather than carrying forward older v4.5/v4.6-interim numbers.
