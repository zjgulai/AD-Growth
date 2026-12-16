---
title: AD-Growth Technical Specification
doc_type: architecture
module: ad-growth
topic: technical-specification
status: stable
created: 2026-12-11
updated: 2026-12-16
owner: self
source: human+ai
---

# AD-Growth Technical Specification

## Business objective

Deliver a high-throughput maternal ad intelligence and ROAS leak remediation engine for Momcozy, benchmarked against Eufy, Elvie, Medela, and Spectra.

## Pipeline contracts

1. **Dual-entry ingestion**: Entry A accepts CSV uploads and Meta Ad Library-like aliases. Entry B can use Apify plus asynchronous landing-page hero extraction.
2. **Multimodal perception**: FFmpeg extracts 0.5s, 1.5s, and 2.8s hook frames plus short mono audio. A vision model compresses evidence into a factual digest. SHA-256 disk caching avoids repeated spend.
3. **Strict classification**: Sixteen closed maternal-domain dimensions are produced with `temperature=0.0`. Near-duplicate variants fold into `variant_count` before inference.
4. **Decision layer**: DuckDB persists typed rows and batch telemetry. Longevity weighting uses `ln(days_active + 1) * sqrt(variant_count)`. White-space cells rank competitor strength against Momcozy under-indexing.
5. **Action surfaces**: FastAPI war-room, signed Feishu/DingTalk cards, and FastMCP tools expose the same store and services.

## Compliance guardrail

The engine must not generate claims that a product cures, prevents, or treats mastitis or other medical conditions. Counter-creative guidance must use comfort, convenience, verified suction specifications, and insurance eligibility language.

## v4.0 NA/EU architecture governance

1. **Budget constitution**: monthly spend is capped by `min(cash_cap, previous_month_spend × MoM multiplier, target_GMV / target_ROI)`. The binding constraint is explicit. A 12% mobility reserve is hard-isolated from the regular 88% platform matrix; authorization is not consumption. Integer allocations use the largest-remainder method and must reconcile exactly.
2. **NA/EU financial isolation**: EU planning strips VAT-OSS before refund and margin calculations; NA uses pre-tax USD. FX and VAT are explicit planning assumptions rather than silently universal constants.
3. **TCPL calibration**: effective AOV is tax-adjusted and refund-adjusted. Real TCPL uses gross margin minus target net margin. Under-attribution tolerance is `1/(1-u)-1`, so a 50% click-to-site loss doubles the allowable platform-display CPA. LTV credit is applied only with independent evidence of `LTV/CAC >= 3.0`.
4. **T6 monitor**: pace and rolling seven-day ROI are evaluated together. Surge, stall, front-loading, and night-spike anomalies map to bounded ACT instructions. Demo channel data is explicitly labeled and caller-supplied channel input is supported for future CSV connectors.
5. **Meta preflight**: the system generates compliant three-layer names and dynamic UTM strings before publish. It compiles six TCPL-anchored rule specifications for human application; it does not write to ad accounts.
6. **Navigation containment**: the v3.8 five-step top navigation remains fixed. v4.0 capability is contained in secondary Lapis segments inside diagnostics/reconciliation and inventory/scheduling.

## v4.1 workbench operating-loop extension

1. **Batch time series**: Meta CSV imports persist `meta_performance_batches` snapshots with spend, revenue, conversions, Exec ROAS, CEO Halo MER, CEO full CAC, weighted LPV rate, and summary JSON. Only the newest thirty batches are retained. `compute_latest_batch_trend` compares the newest two batches without inferring direction incorrectly.
2. **21-column action ledger**: executed ticket records use exactly `ACTION_LOG_21_COLUMNS` and start as `PENDING_REVIEW`. When later Meta evidence exists, CPA degradation of at least 20% or ROAS degradation of at most -20% becomes `ROLLBACK_REQUIRED`; otherwise the review becomes `PASSED`. Operators can mark rollback completion and export the ledger as UTF-8-BOM CSV.
3. **T6 evidence priority**: uploaded T6 pacing CSV outranks tracks derived from uploaded Meta Ads Manager CSV, which outranks the explicitly labeled demo baseline. T6 upload enforces `.csv`, 10MB, UTF-8-BOM/GB18030 decoding, Chinese/English headers, and no fabricated time-split anomalies for derived data.
4. **Cloud staging priority**: AD-Agent card delivery prefers a connected local repository, then creates a draft GitHub pull request containing `.md`, `.graph.json`, and `.manifest.json` under `staging/ad-growth/`, then falls back to local staging. `cards/` and traversal remain fail-closed.
5. **Workbench containment**: latest-batch KPI trend chips, the rollback pill, ticket execution buttons, T6 controls, Action-Log filtering, and Cmd+K are implemented in split static assets. The top navigation remains exactly five `.nav-link` buttons, guest users do not see write controls, and the zero-gradient visual constitution remains binding.
6. **RBAC and concurrency**: Action-Log writes, rollback resolution, and T6 mutation are operator/admin write operations; guests receive 403. DuckDB writes remain serialized through `DB_WRITE_LOCK`.

## v4.2 content factory and compliance-veto extension

1. **Deterministic TrustBriefs**: `SKU_TRUST_FACTS` binds each of the six maternal SKUs to objective product facts. The generator omits unverified numeric fields instead of inventing them. NA copy uses FDA-registered/FDA-cleared context, IBCLC-informed support, FTC disclosure, and eligible insurance self-check language. EU copy uses CE/MDR positioning, LFGB/BPA-free material language, VAT-transparent pricing, localized disclosure, and never imports US insurance mechanisms.
2. **Content factory output**: `generate_trust_content_pack` returns a TrustBrief, three TikTok 3-second hooks, four-dimensional paid-ad copy, visual do-not-shoot guidance, and an Amazon Listing/PDP 6-8s persuasion chain. Hook text is hard-limited to 12 English words and at most two benefit tags. Personas are deterministic slices for first-time expecting parents, second-time working mothers, and gift buyers.
3. **Four independent serial vetoes**: G1 checks fact anchoring and market mismatch; G2 checks mom-shaming, authenticity, focus, dignity, and privacy; G3 checks FTC/GDPR creator disclosure and EU unsupported green claims; G4 checks medical-treatment lexicon and infant/newborn camera escalation. Any blocked gate yields `BLOCKED_VETO`. Infant presence yields `HUMAN_FINAL_REVIEW_REQUIRED` when no gate is blocked and never automatic pass.
4. **Machine-screen boundary**: `can_publish_auto` is always false. The verdict is preliminary screening evidence for humans, not publishing authorization.
5. **Persistence and RBAC**: compliance preview is read-only compute available to guests. `save_audit` and `save_log` are runtime-enforced operator/admin write operations and persist to DuckDB `compliance_audit_logs` inside `DB_WRITE_LOCK`. The endpoints are also inside the heavy POST rate-limit surface.
6. **KB bridge fail-close**: local staging and cloud GitHub draft-PR dispatch audit generated Markdown before writing. `BLOCKED_VETO` returns `blocked_by_compliance_veto` before disk or GitHub mutation.
7. **Frontend containment**: content generation and audit tools live inside secondary Lapis segments under `03 品类情报`; top navigation remains exactly five `.nav-link` buttons, `cmdk.js` remains the final script, and zero-gradient visual rules remain binding.

## v4.3 omnichannel decision-support extension

1. **Amazon four-layer routing**: bilingual Amazon Search Term Reports are parsed, total rows stripped, and repeated rows aggregated by normalized search term, match type, and campaign. Terms route into `HARVEST_EXACT`, `EXPAND_PHRASE_BROAD`, `NEGATIVE_EXACT_BAYES`, or `OBSERVE_HOLD`. High-converting broad/auto terms absent from the exact keyword matrix are marked `uncovered_gold_term` and receive a bounded exact-harvest experiment suggestion.
2. **Bayesian negative protection**: prior CVR is `0.03` and `kappa=20`. Posterior CVR and posterior ACOS are computed centrally in Python. A zero-order term with 12 clicks on a `$200` AOV product remains protected in `OBSERVE_HOLD`; mature 14-day waste can become `NEGATIVE_EXACT_BAYES` only after the strict click, actual-ACOS, and posterior-ACOS gates. Reports younger than 14 days are `UNDER_14D_LOW_CONFIDENCE` and freeze aggressive negative output.
3. **Brand and A10 dimensional contracts**: brand defense uses `bid_max = AOV × CVR_brand × target_ACOS / 100`; `$200 × 10% × 25% / 100 = $5.00`. Non-brand organic Top1-Top3 terms with actual ACOS above `target × 0.85` receive `TOP3_CANNIBALIZATION_DOWNSHIFT`, a bounded `-12%` readonly suggestion, and a seven-day recovery line. TikTok external clicks use a `3.2x` planning weight and inventory below 90% blocks external heating.
4. **Creator NetCVR detox**: creator rows compute `NetCVR = CVR × (1 - RFR)`. EU GMV is stripped of 19% VAT before refund retention. Net contribution deducts refund loss, commission, flat fee, and Spark spend. Coupon leakage uses the deterministic `code_orders >= 10`, `code_orders > max(utm_orders, 1) × 3`, and `views < 5000` rule. Tiers are whitelist Spark scale, watch hook optimization, and detox elimination. Spark adjustment suggestions never exceed `+10%` and carry a five-day rollback window.
5. **Influencer compliance brief**: NA briefs expose `#MomcozyPartner #ad`; EU briefs expose localized ad disclosure plus GDPR portrait/secondary-use authorization language. The creator-facing copy is screened by the existing G1-G4 compliance gate and `can_publish_auto` remains false.
6. **SKU health and honest degradation**: full data uses fixed weights velocity 30, net margin 30, inventory 25, reputation 15. Formal grades are S/A/B/C at 82/68/52 boundaries. Net margin below 5% or TikTok channel net margin below 20% produces `FORBID_PRICE_CUT_USE_GWP`. If COGS/gross margin or inventory dimensions are absent, output switches to `DEGRADED_VELOCITY_ONLY`, uses only `PROVISIONAL_V1/V2`, and leaves financial measurements null rather than borrowing runtime defaults.
7. **Read-only write boundary**: all Amazon and creator recommendations expose `auto_write_allowed=false`. Health scores only order investigation priority. Upload/reset endpoints are operator/admin writes; summaries and brief generation are read-only guest-safe compute. CSV endpoints enforce `.csv` and a 10MB ceiling.
8. **Frontend containment**: new panels live inside existing secondary segments in `02 诊断与对账` and `04 货盘与排期`. `static/omnichannel.js` is a separate split asset, Cmd+K indexes the panels and upload actions, tables use horizontal overflow containers, and top navigation remains exactly five `.nav-link` buttons.

## v4.4 causal incrementality, audience defense, and trigger-hub extension

1. **geo-DiD evidence contract**: bilingual geo experiment CSVs support treatment/control revenue, pre-trend, incremental spend, platform-attributed ROAS, holdout contamination, and optional cannibalization columns. Rows marked `holdout_contaminated=true` or with absolute pre-trend drift of at least 4pp are excluded before any causal calculation. Incremental revenue is `treat_post - treat_pre × control_post / control_pre`; true `iROAS` is total incremental revenue divided by total incremental spend, while weighted platform ROAS remains a separate attribution diagnostic.
2. **Scaling gate**: valid pairs below three produce `honest_low_sample=true` and `confidence_pct=null`. Controlled scaling is allowed only when `iROAS>=1.5`, confidence is at least 95%, and both brand-keyword crowding-out and organic cannibalization are absent. Otherwise output is `HOLD_INSUFFICIENT_EVIDENCE` or `FREEZE_ATTRIBUTION_BUBBLE`; no confidence is fabricated.
3. **Hill marginal ROAS allocation**: each channel uses a Hill saturation curve with analytic marginal derivative. Reallocation preserves the total regular 88% budget, never touches the 12% mobility reserve, enforces a per-channel ±20% move cap, and remains `auto_write_allowed=false` decision support.
4. **T4 audience governance**: RFM operational score and LTV strategic value are independent tracks. Exclusion priority is negative feedback, high-refund, recent-buyer, then positive/lookalike. `effective_size = max(0, round(base + addon × incremental_rate - exclusion × overlap_rate))`. Exclusion packs stale for at least four days produce `P0_GLOBAL_EXCLUSION_BLOCK`; positive packs stale for at least four days produce `P1_POSITIVE_PACK_FROZEN`.
5. **B7 click-fraud and hijack radar**: fraud evidence uses three signatures only: `cvr_zscore<-2.5` with `clicks_zscore>2.0`, budget exhaustion before noon or at least 85% spend before noon, and more than 35% of clicks in 09:00-11:00. Any two signatures produce `P0_CLICK_FRAUD_SUSPECTED`; one produces `P2_TRAFFIC_WATCH`. Any unauthorized third-party seller produces `P0_LISTING_HIJACK_ALERT`.
6. **Cross-domain Trigger Hub**: nine engines feed one synthesis pass. Symptoms are folded by root cause with `folded_symptom_count` and source-engine evidence. Absolute ordering is compliance, safety/tracking/defense, inventory/margin, then growth/causal optimization. The Hub does not mutate accounts.
7. **Strategic-conflict schema**: conflict cards expose `conflict_id`, `conflict_type`, `sku_or_channel`, `side_a_growth_claim`, `side_b_constraint_claim`, `winning_rule`, and `arbitration_decision`. Inventory and margin constraints outrank growth claims; causal evidence vetoes platform-attributed expansion when `iROAS` is insufficient or cannibalization is present.
8. **Persistence and API boundary**: causal and defense snapshots live in dedicated DuckDB rows managed by `ad_growth/causal_store.py`; orchestration lives in `causal_service.py`; endpoints live in `causal_router.py`. `GET /api/v4/trigger-hub`, `/api/v4/causal/summary`, and `/api/v4/defense/summary` are guest-readable. Upload/reset endpoints are operator/admin writes with `.csv` and 10MB validation. Sample endpoints remain read-only.
9. **MCP contract**: `ad_growth/causal_mcp_tools.py` registers exactly four tools: `evaluate_geo_did_incrementality_csv`, `optimize_hill_marginal_roas_allocation`, `audit_t4_audience_freshness_and_click_fraud`, and `run_cross_domain_trigger_hub`, bringing the registry from 35 to exactly 39 tools.
10. **Frontend containment**: top navigation remains exactly five `.nav-link` buttons. `01 今日决策` has three secondary segments: `今日经营总览`, `跨域异常路由 & 冲突仲裁 (Trigger Hub)`, and `geo-DiD 真实增量 & Hill 边际分配`. `02 诊断与对账` adds `T4 人群新鲜度锁 & 反欺诈雷达`. `static/causal_os.js` is a separate split asset, Cmd+K registers the three panels, all tables use overflow containers, and zero-gradient Light/Dark styling remains binding.

## v4.5 live-radar, multi-cut, VoC, and skill-protocol extension

1. **Entry-C cost funnel**: `ad_growth/live_radar.py` exposes `run_entry_c_two_stage_radar(store, *, competitor_domain_or_brand="eufy.com", market="NA", provider="auto", max_ads=120, persist_winners=False)`. Stage 1 scans metadata; Stage 2 classifies and audits only ads meeting the runtime evergreen threshold. `cost_receipt` separates production-equivalent `data_api_calls`/`data_api_cost_usd`, measured provider traffic `actual_external_data_api_calls`/`actual_external_cost_usd`, `estimated_llm_tokens`/`estimated_llm_cost_usd`, and `multimodal_waste_saved_pct`.
2. **Live provider safety**: optional ScrapeCreators `/v1/facebook/adLibrary/search/ads` and TikHub `/api/v1/tiktok/ads/search_ads` adapters use header credentials, cursor/page pagination, market country mapping, and `safe_fetch_bytes`; TikHub uses the controlled POST extension. Private, loopback, local, and cloud-metadata targets are rejected. Replay mode is deterministic, labeled, zero-external-cost, and provider failure marks `provider_used=deterministic_replay` rather than masquerading as live data.
3. **Multi-cut topology**: `analyze_multi_cut_topology` clusters same-brand mother shoots by hints, normalized hook roots, or 3-gram Jaccard at `dedup_shingle_threshold`; reports duration/placement matrices and leverage ratio. `build_one_shoot_three_cuts_pack` returns one-set props/lighting, 6s/15s/30s timelines, anti-disparagement rules, and per-cut P0 compliance verdicts.
4. **VoC closed loop**: `parse_competitor_reviews_csv` accepts bilingual columns, extracts `rating <=2` or explicit negative complaints, redacts email/phone/handle PII, enforces concise verbatim evidence, maps six failure clusters, applies inventory/margin rerouting, and returns three-cut scripts, Amazon 6-8s objection handling, testing-slot recommendations, and compliance badges.
5. **SKILL.md discovery**: `/skills/momcozy-ad-growth/SKILL.md`, `/skills/momcozy-ad-growth/workflows/{morning-patrol|competitor-raid|voc-counter|causal-arbitration}.md`, and `/api/v4/skill-manifest` expose the v4.5 protocol version, active preset, runtime context, and the then-current MCP registry. Header token or session-cookie authentication is required in production; query tokens are forbidden and secret values are never rendered.
6. **Persistence and API boundary**: `live_radar_store.py` owns `entry_c_radar_runs` and `competitor_voc_snapshots`; `live_radar_router.py` owns radar scan/summary, VoC summary/upload/reset/sample, and skill endpoints. Scan/upload/reset are operator/admin heavy POSTs; summaries remain guest-readable.
7. **MCP and frontend contract**: `live_radar_mcp_tools.py` registers exactly `run_entry_c_micro_cent_radar`, `build_one_shoot_three_cuts_production_pack`, `mine_competitor_negative_reviews_to_counter_pack`, and `export_agent_skill_md_bundle`, bringing the total from 39 to 43. `03 品类情报` gains `Entry-C 微美分雷达 & 一拍三剪` and `竞品差评 VoC 直通车`; `.nav-right` gains a non-`.nav-link` `SKILL.md` pill; the top navigation remains exactly five buttons and `static/live_radar.js` carries the new behavior.

## v4.6 executable data router and tools navigator extension

1. **One catalog, one engine**: `ad_growth/data_catalog.py` encodes 43 connectors across 7 scenarios with measured per-call pricing, pricing model (PER_CALL/PER_RESULT/PER_UNIT_MATRIX and variants), quota pool assignment, access path, waterfall rank, latency, anti-burn notes, and trap flags. The cost calculator contrasts waterfall routing (~$0.58/week) with traditional SaaS (~$396/week) for the reference workload and computes price-trap multipliers (up to ~324x) rather than hardcoding them.
2. **Provider extraction**: `ad_growth/provider_clients.py` owns the ScrapeCreators/TikHub fetchers and normalizers plus `fetch_monid_sft_endpoint` (POST `/v1/run`, Bearer + `X-Monid-Client: cli`, terminal statuses COMPLETED/FAILED/BLOCKED/STOPPED/TIME_OUT). `live_radar.py` re-exports the moved symbols; the v4.5 `safe_fetch_bytes` monkeypatch seam and step19 suite pass unchanged.
3. **Pool-level quota ledger**: `data_hub_store.py` owns `data_hub_policy`, `data_hub_quota_ledger`, and `data_hub_md_cache` behind `DB_WRITE_LOCK`, plus SHA-256 markdown blobs under `data/md_cache/` with 7-day TTL. Quota decrements per shared pool: `sft_social` 50/hour + 200/day six-platform shared, `sft_global` 300/day. One YouTube run plus one Reddit run consumes exactly 2 units of the same pool.
4. **Router semantics**: `data_router.py` implements discover/inspect/run with cache-first replay (zero cost, zero quota), hard circuit breakers (`max_cost_zero_lock`, per-run cap, daily workspace cap persisted in `data_hub_policy`), and waterfall fallback. 4xx/5xx responses and empty results whose upstream reports zero cost consume no paid wallet; if an empty successful response still carries a nonzero upstream charge, that exact charge is ledgered rather than rewritten to `$0`. 404 is `NO_DATA_TARGET_UNAVAILABLE` and never triggers demotion; pool exhaustion returns `BLOCKED_MAX_COST_ZERO_QUOTA_REACHED` without silently charging a paid wallet; SFT timeouts are >= 20 s.
5. **Social VoC direct feed**: `normalize_social_voc_rows` maps YouTube/Reddit content into canonical rows consumed by the public `voc_miner.parse_competitor_reviews_rows(rows, channel)` entry, reusing `_redact_pii`, negative filtering, clustering, SKU rerouting, three-cut packs, Amazon objection handling, and compliance gates verbatim.
6. **Credential/API/MCP boundary**: `credential_vault.py` encrypts eight provider keys at rest, resolves runtime priority `web_vault > env > empty`, pins verify probes to official domains, and hot-reloads Entry-B/Entry-C/Data Hub/LLM proxy consumers without plaintext exposure. `data_hub_router.py` exposes `/api/v4/credentials` plus `/api/v4/data-hub/{catalog,calculate-cost,inspect,policy,run,social-voc-ingest,purge-cache}`; credential mutation/verify and policy mutation are admin-only, execution operator/admin. `data_hub_mcp_tools.py` registers exactly five tools (`list_provider_credentials_readiness`, `discover_and_inspect_data_connectors`, `execute_budget_guarded_data_collection`, `ingest_free_youtube_reddit_voc_to_counter_pack`, `calculate_data_stack_unit_economics`), expanding the registry to the v4.6 tool count. `MONID_API_KEY`/`MONID_API_BASE`/`DATA_HUB_PER_RUN_CAP_USD`/`DATA_HUB_DAILY_CAP_USD` plus optional provider fallbacks enter config and secret-leakage scanning.
7. **Frontend contract**: the 05 view splits into `参数与预设` and `数据源路由与密钥保险箱` sub-panels; datahub markup renders from `static/data_hub.js` into its mount point keeping `index.html` under 1000 lines. `/tools` is an independent navigator with filtering, cost comparison, Inspect & credential drawer, copyable snippets, EU fanout estimation, and Light/Dark sync; it inherits middleware auth with zero new code. Admin can save/verify/clear vault keys in both surfaces while Operator/Guest receive read-only status only. Cmd+K gains data-hub/tools commands and `param:`/`preset:` actions re-activate the params sub-panel first. Version-locked assertions in historical suites track the then-current tool count and external script count; the `index.html` line budget is honored by construction.

## v4.7 EMG-MCP standard extension

1. **Canonical remote MCP**: production MCP is `https://aigc.sagegogo.com/mcp` (`product_slug: ad_growth`). It is strictly separate from `https://ad.sagegogo.com/mcp/`, which belongs to the AD-Agent knowledge-base retrieval preset.
2. **51-tool catalog**: the v4.7 registry contains exactly 51 tools. Every tool carries complete MCP annotations and belongs to exactly one of six job toolsets.
3. **In-process Streamable HTTP**: `/mcp` shares the FastAPI store and `DB_WRITE_LOCK`. It supports initialize, ping, tools, resources, prompts, batch JSON-RPC, SSE keepalive, toolset filtering, and three-role Bearer/session RBAC. Transport abuse guards are part of the contract: at most 16 messages per batch, 12MB request bodies, 4MB serialized responses, 120 RPC messages per minute per authenticated principal, and 12 resource-intensive tool calls per minute per principal/tool.
4. **Async job handoff**: seven heavy tools use a 45-second bounded sync window. Timeout returns `ACCEPTED_ASYNC_RUNNING` with a job ID while the shielded job continues in a registry-owned background loop. Guests can long-poll through read-only `get_mcp_job_status`; operators can cancel jobs.
5. **Zero-lock stdio proxy**: `mcp_server.py --remote` delegates to `ad_growth/mcp_proxy.py` before importing local DuckDB dependencies. The proxy forwards newline JSON-RPC to remote `/mcp` and keeps stdout protocol-clean.
6. **Discovery and documentation**: `/api/v4/mcp-manifest` and `/.well-known/mcp.json` publish the same zero-secret manifest. `/tools` includes host config generation, online handshake validation, and admin-only encrypted MCP token rotation. The formal protocol lives in `docs/MCP_STANDARD_v1.md`.

## v4.9 Live Autopilot extension (Exa / Monid / TikHub)

1. **Credential vault**: `PROVIDER_KEY_SPECS` grows from 8 to exactly 9 keys by adding `EXA_API_KEY`, pinned to `api.exa.ai` and `mcp.exa.ai`. Secrets stay encrypted at rest as `enc:v1:`; admin listing shows only the last four characters while operator and guest receive no masked preview. Exa verification defaults to local format validation (`FORMAT_VALID_UNVERIFIED`, zero HTTP, zero cost). An explicit paid probe requires `max_cost_zero_lock=false`, `allow_monid_paid_wallet=true`, and available daily budget, posts a single `lite` query to the pinned `https://api.exa.ai/search` endpoint, and writes a cost ledger entry.
2. **Policy and budget**: `data_hub_policy` adds boolean `allow_monid_paid_wallet` (default `false`) with an idempotent alter-table migration for existing DuckDB files. `max_cost_zero_lock` takes absolute precedence. Disabled wallet paths return `BLOCKED_MONID_PAID_WALLET_DISABLED`; enabled paths respect per-run and daily workspace caps. Paid reservations reject non-positive estimates; ledger entries for successful, failed, cancelled, and timed-out paid calls with positive cost remain counted in `spend_today_usd`.
3. **Exa contract**: `exa_client.py` calls only `POST https://api.exa.ai/search` and `POST https://api.exa.ai/contents` with `x-api-key`, timeouts, `follow_redirects=False`, and response size limits. `auto` mode sends `contents.highlights=true` and `contents.extras.links=25`; `lite` sends highlights only. Results normalize title, URL, author, date, highlights, and outbound links; `costDollars.total` is preferred for cost receipting as an estimate.
4. **Monid contract**: `monid_client.py` implements `/v1/inspect`, `/v1/run`, polling `/v1/runs/{runId}`, and `/v1/runs?limit=1`. Success requires lifecycle `COMPLETED`, a 2xx `providerResponse.httpStatus` when present, and non-empty `output`. Non-2xx upstream responses, non-completed runs, or empty output charge `$0.00`, skip caching, and raise a readable `UpstreamProviderError`. Cost uses `cost.value` or `billing.actualCost` scaled from micro-dollars.
5. **TikHub contract**: `tikhub_client.py` uses `/api/v1/youtube/web/search_video` and `/api/v1/youtube/web_v2/get_video_info_v2` to extract description URLs and `CODE/PROMO/OFF` promo codes into existing affiliate fingerprints. TikTok creator checks use public profile/post endpoints to compute median plays and engagement rate on recent samples; they never claim completion rate or definitive authenticity.
6. **Live orchestration and cache**: new paid connectors live outside `free_zero` and never bypass paid gates with a zero estimate. Scoped cache keys include scenario, query, market, active workspace slot, connector/provider, and request parameters; cache entries persist rows plus provider/source metadata. Cache hits return stored rows and source evidence at `$0.00` without HTTP. Business snapshots follow the active workspace slot while credentials, policy, and quota ledger remain on the root database.
7. **Brand Guard and Competitor Aff**: Brand Guard auto selection tries configured direct paid SERP keys first, then Monid paid wallet when enabled and budgeted, then labeled replay/uploaded CSV. Monid SERP items are normalized to paid rows and reuse the same P0 enforcement rules. Competitor Aff runs Exa and TikHub sweeps in parallel within budget and feeds normalized touchpoints into existing channel classification, strategic signals, and margin-safe poaching; top-level `data_source_mode` remains `live_provider` with per-row `provider_mode` labels.
8. **MCP contract**: the catalog grows from 55 to exactly 58 tools through `exa_discover_competitor_affiliates_and_gaps` (`omnichannel`, operator), `monid_live_brand_bidding_serp_sweep` (`causal_defense`, operator), and `tikhub_harvest_youtube_and_creator_signals` (`omnichannel`, operator read-only). All three carry four boolean `ToolAnnotations`, belong to `HEAVY_ASYNC_TOOLS`, and emit zero secret material.
9. **Frontend**: existing panels gain engine readiness indicators, the Monid paid-wallet toggle, cancellable staged progress, and dollar cost receipts. No primary or secondary navigation is added; new mode/status enums are mapped in `ui_craft.js`; static assets use `?v=4.9.0`.

## v4.8 Brand Guard and Competitor Aff intelligence extension

1. **Paid SERP boundary**: Litescrape/DataForSEO rows are normalized at the provider boundary to `serp_item_type=paid`, position, title, description, display URL, ad URL, and advertiser domain. Organic rows must never be represented as paid-ad evidence. `execute_routed_collection()` supports backward-compatible `force_refresh` and `serp_result_type` controls; Brand Guard uses forced paid refresh while preserving cost receipts, quotas, waterfall trace, and cache isolation.
2. **Brand Guard**: scans exactly one of US/CA/GB/DE/FR per request, unwraps nested URLs statically without network by default, optionally walks at most eight public-network hops with per-hop SSRF/DNS validation that rejects private, CGNAT/shared-address-space, and IPv4-mapped metadata targets, and extracts Impact, ShareASale, Awin, CJ, Rakuten, PartnerBoost, Linkbux, BrandReward, Refersion, Everflow, Levanta, Archer, Amazon Associates, Skimlinks, Sovrn, and generic UTM affiliate fingerprints. Affiliate fingerprint anywhere in the chain takes precedence over official-domain whitelist treatment. Unknown non-whitelisted intercepts enter review instead of being force-classified.
3. **Competitor Aff**: classifies touchpoints into editorial authority, niche creator, paid-search comparison arbitrage, deal/coupon velocity, or honest unknown review; aggregates competitor network and Amazon-attribution posture; detects the four v4.8 strategy signals; computes margin-safe poaching commissions after EU VAT stripping, refund-rate deduction, net-contribution floor, fan-discount cost, and inventory rerouting.
4. **Interfaces and persistence**: DuckDB stores latest single-row Brand Guard and Competitor Aff snapshots behind the existing write lock. HTTP exposes summary/scan/uncloak/upload/reset/sample/export and poach-brief routes with guest/operator/admin separation. MCP grows from 51 to exactly 55 tools; the two scan tools use async handoff, network uncloak dynamically escalates to operator, and pure stored competitor-aff summary reads dynamically downgrade to guest. Poach-planner attacker-controlled text fields have zero-trust character caps; MCP poach batches are limited to 100 rows, 256KB of CSV input, and a 1MB cumulative planner-output budget before the transport response cap.

## v3.0 dual-brain extension

v3.0 combines the existing market-intelligence engine with AD-Agent-style operating rules.

1. **SKU economics gate**: maintain a maternal SKU registry with AOV, gross margin, TikTok net margin, inventory rate, LTV, Amazon halo, and insurance eligibility. Block or reframe recommendations when TikTok margin falls below 20% or inventory falls below the Amazon safety threshold.
2. **Dual-caliber lens**: isolate platform execution metrics in USD from CEO full-business metrics in RMB. ROAS must be computed as `SUM(revenue) / SUM(spend)`, never as an average of row-level ROAS values.
3. **G0-G8 diagnostics and P0-HALT**: freeze write recommendations when tracking delay, event quality, offline order mismatch, duplication, or attribution maturity makes optimization evidence unreliable.
4. **TCPL 80/20 scheduler**: separate Scaling and Testing budget slots, cap concurrent testing ads, compute Day-7 fair-share elimination lines, and prevent over-dilution of new creative tests.
5. **Eight-gate five-part tickets**: express write recommendations as anomaly, evidence, root cause, single-variable action, and impact/rollback criteria after passing account, permission, sample, cooling, approval, execution, reconciliation, and rollback gates.
6. **Knowledge staging bridge**: convert winning counter-creative patterns into auditable nine-field Markdown cards for an AD-Agent staging review flow. Generated cards remain drafts until human approval.
7. **Real-time category stream**: stream category classification progress through Server-Sent Events so the war-room can render ad-level state, pain-point distribution, cost, latency, leak alerts, and evergreen winners incrementally.


## v3.1 Meta Ads Manager CSV extension

v3.1 connects real Meta Ads Manager exports to the v3.0 decision engine.

1. **Bilingual header reconciliation**: support English, Simplified Chinese, and Traditional Chinese Meta exports, including dynamic currency suffixes. Decode UTF-8-BOM and GB18030/GBK files produced by Chinese Windows Excel workflows.
2. **Numerator/denominator safety**: strip blank, `Total`, `总计`, and summary rows before computing `SUM(revenue) / SUM(spend)`. Aggregate By-Day rows by ad before deriving CTR, funnel ratios, spend, and revenue. Because cross-day reach overlap is not recoverable from a By-Day export, frequency uses the explicit single-row value when available or the conservative `SUM(impressions) / SUM(daily reach)` lower bound, and the audit report marks it for human review. Missing funnel measurements remain unknown (`0`) rather than being filled with healthy-looking synthetic ratios.
3. **Currency gate**: detect USD, CNY/RMB, HKD, EUR, GBP, CAD, and AUD from headers, explicit currency columns, or currency symbols; normalize media execution metrics to USD while retaining audit metadata. Mixed-currency or conflicting-currency uploads are rejected instead of being normalized with one incorrect FX rate.
4. **Historical peak CTR**: persist uploaded Meta performance in DuckDB and preserve the strongest observed peak CTR across repeated weekly uploads for fatigue detection.
5. **Maternal naming inference**: infer Momcozy SKU, channel, and 80/20 campaign role from campaign, ad-set, and ad names while allowing explicit CSV fields to override inference.
6. **Cross-brain inheritance**: reuse right-brain landing-page message-match state by ad ID or headline. Insurance/FSA ads with ATC at least 3% and IC/ATC below 55% are treated as L4 insurance checkout leaks.
7. **Operational outputs**: expose CSV upload, sample download, reset, mapping audit, and persisted diagnosis through the war-room, FastAPI, and the eleventh MCP tool.

The CSV importer is a decision-support ingestion layer. It must not fabricate ad-account writes or unmeasured funnel performance. Missing or unrecognized spend columns are hard validation errors. HTTP and MCP imports are limited to CSV files of at most 10MB so a malformed export cannot exhaust local memory.

## v3.2 visual workspace and runtime configuration extension

v3.2 turns the long-page war-room into a four-workspace spatial App Shell and makes operating thresholds live-configurable.

1. **Workspace navigation**: the UI separates the real-time category war-room, Meta CSV/G0-G8 ticket desk, competitor intelligence audit, and runtime configuration center. A slide-over inspector presents ad evidence, counter-briefs, webhook previews, import audits, and knowledge cards without raw-JSON-only modals.
2. **Single runtime source of truth**: `ad_growth/runtime_config.py` stores scalar parameters and six-SKU economics profiles in DuckDB. `/api/runtime-config` reads active values; `PUT` validates and persists patches; `/api/runtime-config/reset` restores factory defaults. Unknown keys, non-finite numbers, out-of-range scalar values, unknown SKUs, and invalid SKU numeric ranges are rejected.
3. **Live engine binding**: economics gates, G0-G8 decision thresholds, TCPL slot math, Meta CSV CNY/RMB FX normalization, evergreen winner thresholds, creative-deduplication thresholds, and SSE pacing read runtime values without requiring a server restart.
4. **v3.1 safety preservation**: L4 landing-page-only leaks still outrank learning locks because their action does not edit the live ad; zero exported post-click ratios remain unmeasured rather than proof of health or failure; Meta CSV uploads retain the 10MB limit, strict purchase-like `Results` handling, mixed-currency rejection, and conservative By-Day frequency disclosure.
5. **Frontend safety**: dynamic CSV, ad, ticket, competitor, and configuration content rendered through `innerHTML` must use the page's escaping helpers. The funnel pills display `未测` for zero-valued unmeasured metrics instead of coloring them as confirmed failures.

The configuration center is an operations-control surface. It changes decision thresholds and economics assumptions, but it does not authorize autonomous ad-account writes.

## v3.2.1 MCP runtime governance extension

v3.2.1 expands the MCP server to 13 tools by exposing runtime configuration as a governed operations surface.

1. **Precision config retrieval**: `get_runtime_config` supports keyword, group, and SKU filtering so agents can inspect exact active values, calibers, formulas, provenance, valid ranges, and modified state without loading the entire configuration payload.
2. **Auditable config mutation**: `update_runtime_config` accepts native or JSON-encoded patches, supports `dry_run`, rejects unknown keys/SKUs, rejects non-finite and out-of-range values, returns before/after diffs, persists valid changes, and immediately reports sentinel SKU gate impacts.
3. **Cross-process hot reload**: runtime configuration readers monitor both the DuckDB file and its WAL revision. A change written by the MCP stdio process is visible to the already-running FastAPI war-room process without restarting either process, and vice versa.
4. **v3.1 import safety preservation**: the MCP Meta CSV importer retains `.csv`-only validation, file existence checks, and the 10MB safety limit.

MCP configuration edits remain decision-support operations. They do not authorize autonomous ad-account writes.


## v3.3 maternal business scenario presets extension

v3.3 turns the runtime configuration center into a scenario-level operating system.

1. **Built-in scenario presets**: `daily_steady` preserves factory baselines; `peak_promo_scale` relaxes front-end acquisition thresholds, concentrates 85% of budget in Scaling, compresses testing/graduation windows to 7 days, shortens cooldown to 12h, and raises the inventory lock to 92%; `tiktok_profit_defense` raises TikTok target ROAS to 9.0x, net margin to 22%, stop-loss ROAS to 1.8x, tightens the spend trigger to 1.2× TCPL, and raises the 3-second hook benchmark to 28%.
2. **SKU preservation invariant**: built-in presets update scalar rule/risk-threshold parameters only. They must not overwrite real SKU inventory, AOV, margin, LTV, halo, or insurance data. Custom presets may optionally include the six-SKU economics snapshot and restore it when reapplied.
3. **Custom preset CRUD**: users can save the currently effective parameters as a named custom preset, optionally with a SKU snapshot, list active/inactive state, delete custom presets, and are prevented from deleting built-ins. Presets persist in DuckDB and participate in the same cross-process hot-sync surface as runtime configuration.
4. **Governed interfaces**: the war-room exposes a preset card wall, active-scenario header pill, one-click apply, and custom save/delete controls. FastAPI exposes list/apply/save/delete endpoints. MCP expands to 17 tools through `list_config_presets`, `apply_config_preset`, `save_custom_preset`, and `delete_custom_preset`.
5. **Validation preservation**: preset creation and application continue to reject unknown keys, unknown SKUs, non-finite values, and out-of-range values. The v3.1 CSV safety contract, unmeasured funnel semantics, and v3.2 learning-lock/L4 priority ordering remain unchanged.

Scenario presets remain decision-support configuration. They do not authorize autonomous ad-account writes.


## v3.4 executive weekly snapshot exporter extension

v3.4 adds a zero-external-CDN executive report surface for weekly leadership reviews.

1. **Standalone print-ready HTML**: `ad_growth/report_exporter.py` renders a self-contained white-background A4 report with exact print color adjustment, page-break controls, no external script or stylesheet dependency, and a browser `window.print()` action for PDF export.
2. **Six executive modules**: the report bundles the cover executive summary and active scenario/L0/data-source banner, C1-C23 dual-caliber scorecard, six-SKU margin and inventory risk matrix with TCPL 80/20 slot schedule, prioritized G0-G8 five-part tickets, category pain/brand benchmark/whitespace/landing-page leak sections, and an active parameter-caliber-formula appendix highlighting non-default values.
3. **Live governance inputs**: the exporter reads the same DuckDB-backed runtime configuration, active scenario preset, Meta performance snapshot, SKU economics gates, right-brain category store, and whitespace rankings used by the war-room and MCP tools.
4. **Safety and output controls**: unmeasured funnel values remain `未测` rather than red failed measurements; export file paths must end in `.html` or `.htm`; generated reports land in ignored `data/reports/` by default; API export supports preview or attachment download without weakening CSV size, currency, or validation rules.
5. **Interfaces**: FastAPI exposes `/api/export-weekly-report`; the war-room header and sidebar expose preview/download actions; MCP expands to 18 tools through `export_weekly_executive_snapshot`.

The exported report is decision-support evidence for human review. It does not authorize autonomous ad-account writes.




## v3.8 gallery decision interface extension

v3.8 reframes the war-room as a light Apple Hardware Gallery × Lapis Pigment decision system without changing backend business logic.

1. **Five-workspace decision flow**: the interface moves from `01 今日决策` through `02 诊断与对账`, `03 品类情报`, `04 货盘与排期`, and `05 参数口径`, so the operator sees executive KPIs and three daily decisions before technical detail.
2. **Visual constitution**: the default theme uses `#F5F5F7`, `#FFFFFF`, `#1D1D1F`, a single `#0066CC` action color, and Lapis `#586B9F` focus/selection states. Colorful gradients, neon glow, and heavy shadows are forbidden. Matte dark mode is supported without neon semantics.
3. **Split architecture preservation**: the monolithic prototype is ported into `static/index.html`, `static/warroom.css`, and `static/warroom.js`; no inline CSS or JavaScript bundle is reintroduced.
4. **Safety invariants**: dynamic handler arguments use `jsStr`, all rendered user/competitor strings use `escapeHtml`, missing funnel measurements remain `未测`, webhook preview explicitly uses `dry_run=true`, mobile navigation remains reachable through horizontal scrolling, and evergreen legend text follows `evergreen_winner_min_days` instead of hardcoding 45 days.
5. **Operational parity**: Meta/order CSV upload and reset, L0 G2 P0-HALT, SSE category streaming, ticket filtering, SKU planning, runtime configuration editing, scenario presets, KB staging, webhook preview, and executive report export remain backed by the same FastAPI and 20-tool MCP surfaces.

The v3.8 interface remains human-review decision support. It does not authorize autonomous ad-account writes.

## v3.7 automated daily patrol extension

v3.7 turns the war-room into an unattended operating loop for Cron and GitHub Actions.

1. **Five-stage patrol contract**: `daily_patrol.py` synchronizes runtime configuration, refreshes right-brain competitor intelligence, imports optional Meta performance CSVs, reconciles optional Shopify/Amazon order CSVs into the live L0 G2 gate, exports an executive HTML snapshot plus machine-readable JSON summary, and pushes or previews signed dual-brain Feishu/DingTalk cards.
2. **Temporary preset boundary**: `--preset` is scoped to one patrol. AD-Growth snapshots the complete scalar/SKU/active-preset runtime state before applying it and restores that state in a `finally` path, so a scheduled patrol cannot silently overwrite the operator's active scenario.
3. **Exit-code monitoring contract**: exit code `0` means normal completion, `1` means validation/execution/configuration failure, and `2` is reserved for a completed patrol with active L0 P0-HALT when `--fail-on-p0-halt` is enabled. CLI usage errors are normalized to `1` so they cannot be confused with the P0 monitoring signal.
4. **Input safety**: Meta, order, and competitor CSV inputs must exist, use `.csv`, and remain under the 10MB safety ceiling. Empty right-brain ingestion or classification results fail closed instead of wiping the existing analyzed-ad table.
5. **Dual-brain alert card**: Feishu/DingTalk markdown now carries the L0 G2 reconciliation/P0-HALT banner, active preset, CEO/platform dual-caliber KPI, G0-G8 P0 tickets, Momcozy landing-page leaks, dynamic evergreen competitor winners, whitespace opportunities, and report filename. Evergreen winner queries use the live runtime threshold rather than a hardcoded 45 days.
6. **Cloud schedule**: `.github/workflows/daily_patrol.yml` runs at 01:00 UTC (09:00 Beijing Time), supports manual source/preset/SKU/channel/budget/dry-run/fail-on-P0 inputs, uses shell arrays to avoid input injection, serializes overlapping runs, and uploads `data/reports/` artifacts for 30 days.

The patrol remains decision-support automation. It may freeze recommendations and alert humans, but it does not authorize autonomous ad-account writes.

## v3.6 real L0 G2 order reconciliation extension

v3.6 replaces manual G2 discrepancy simulation with real Shopify/Amazon order evidence.

1. **Financial-grade CSV normalization**: Shopify order-detail and sales-summary CSVs plus Amazon business/all-orders reports are decoded as UTF-8-BOM or GB18030; multi-line orders are deduplicated by order id, cancelled/refunded/voided rows are removed, summary rows are stripped, and revenue is normalized to USD with live runtime FX.
2. **Attribution scope control**: `auto` uses explicit Meta UTM/referrer rows when present, otherwise compares against all valid paid store orders; callers may force `all_paid` or `meta_utm_only`.
3. **Exact G2 caliber**: discrepancy is `abs(Meta attributed orders - real net orders) / real net orders * 100%`. The live runtime threshold `l0_order_discrepancy_halt_pct` controls P0-HALT, while direction distinguishes Meta over-reporting from under-reporting/cross-channel halo.
4. **Persistence and propagation**: the latest reconciliation is stored in DuckDB `l0_reconciliation`; Meta CSV re-imports refresh it against the new conversion numerator; web diagnosis, executive reports, and MCP diagnosis all consume the same live L0 state.
5. **Interfaces and safety**: FastAPI exposes order upload/status/reset/sample endpoints; MCP expands to 20 tools through `reconcile_third_party_orders_csv`. Order CSVs are limited to `.csv` and 10MB. The UI provides upload, sample downloads, drag-and-drop, status pills, and reset without weakening the human review contract.

## v3.5 cross-repo AD-Agent staging bridge extension

v3.5 turns AD-Growth knowledge-card staging into a local cross-repository governance workflow.

1. **Environment-driven bridge resolution**: `.env.example` documents `AD_AGENT_REPO_PATH`, `AD_AGENT_AUTO_DISCOVER`, `AD_AGENT_STAGING_SUBDIR`, `AD_AGENT_PYTHON_BIN`, `AD_AGENT_RUN_KB_AUDIT`, `AD_AGENT_AUDIT_ARGS`, `AD_AGENT_AUDIT_TIMEOUT_SEC`, and `AD_AGENT_FALLBACK_STAGING_DIR`. Blank repository path plus auto-discovery searches the sibling `../AD-Agent`; invalid or missing repositories fall back to the local ignored staging directory.
2. **Human-review boundary**: automated writes must remain inside AD-Agent `staging/`. `cards/`, traversal, and escaping the resolved repository root are hard-blocked. AD-Growth never promotes cards into the main AD-Agent knowledge base.
3. **Fail-closed local contract**: generated cards must include the nine required frontmatter fields, `status: draft`, the three required H2 sections, and stay under the AD-Agent 50MB ingest ceiling before any disk write.
4. **Idempotent evidence artifacts**: successful staging emits a Markdown card, ontology `.graph.json`, and `.manifest.json` receipt keyed by SHA-256 content hash. Repeated identical proposals return `idempotent_hit` instead of duplicating files.
5. **External audit evidence**: when a local AD-Agent repository and `src/kb_audit.py` exist, AD-Growth executes it from the AD-Agent repository cwd, preferring that repository's virtualenv Python, with timeout and UTF-8 environment controls. Audit stdout/stderr and return code are recorded in the manifest.
6. **Interfaces**: FastAPI exposes `/api/ad-agent-bridge/status` and upgrades `/api/propose-kb-card` with `pain_point`, `run_audit`, and `dry_run`; MCP expands to 19 tools through `check_ad_agent_bridge_status` and the upgraded `propose_winning_card_to_ad_agent_staging`.

The bridge is a staging and evidence pipeline only. Human review remains the final AD-Agent promotion gate.

## v3.0 safety contract

The v3.0 system produces decision support, not autonomous ad-account writes. Any actual campaign write operation requires explicit human approval and independent account-platform verification.
