# AD-Growth v4.6.0-data-hub: Credential Vault, Executable Data Router & /tools OS

> Built for Momcozy growth and creative teams. Benchmark matrix: Momcozy vs Eufy, Elvie, Medela, and Spectra.

AD-Growth combines market-facing maternal ad intelligence with AD-Agent-style operating discipline: a five-workspace Apple Gallery × Lapis decision interface, slide-over inspector, drag-and-drop bilingual Meta Ads Manager CSV ingestion, currency and summary-row reconciliation, By-Day aggregation with peak CTR recovery, longevity-weighted 16-dimension creative analysis, FFmpeg multimodal enrichment, landing-page leak auditing, SKU margin and inventory gates, C1-C23 dual-caliber economics, G0-G8 diagnostics, TCPL 80/20 testing slots, eight-gate five-part action tickets, knowledge staging, real-time SSE category streaming, Feishu/DingTalk alerts, a local FastAPI war-room, a Cron/GitHub Actions daily patrol runner, and 48 FastMCP tools.

v3.2 centralizes runtime thresholds, channel redlines, TCPL rules, G0-G8 gates, right-brain intelligence parameters, and the six-SKU maternal economics matrix in `ad_growth/runtime_config.py` with DuckDB persistence and cross-process hot reload. v3.3 adds three built-in maternal operating presets (`daily_steady`, `peak_promo_scale`, `tiktok_profit_defense`), custom preset CRUD, and a preset card wall in the configuration center. Built-in presets switch scalar operating thresholds without overwriting live SKU inventory/AOV data; custom presets can optionally freeze a six-SKU snapshot. v3.4 adds a zero-CDN executive weekly snapshot exporter. v3.6 adds real Shopify/Amazon third-party order reconciliation into the L0 G2 gate: multi-line orders are deduplicated, cancelled/refunded rows stripped, EN/ZH CSVs decoded, currency normalized with live FX, Meta-UTM scope auto-detected, and discrepancy beyond the runtime threshold triggers P0-HALT across web, report, and MCP. v3.7 adds `daily_patrol.py` and `.github/workflows/daily_patrol.yml`: a five-stage unattended patrol that syncs a temporary scenario preset, refreshes right-brain competitor intelligence, imports Meta CSVs, reconciles Shopify/Amazon orders into the L0 G2 gate, exports the executive HTML snapshot plus `patrol_summary.json`, and pushes signed dual-brain Feishu/DingTalk cards. Exit code 2 is reserved for `--fail-on-p0-halt`; validation and execution failures return 1. v3.8 replaces the dark neon control-room presentation with a light Apple Hardware Gallery × Lapis Pigment decision system: five workspaces run from morning decisions through reconciliation, category intelligence, inventory planning, and parameter governance, while preserving the split frontend architecture, unmeasured-metric contract, XSS-safe rendering, dynamic evergreen thresholds, and matte dark mode. v4.0 adds NA/EU budget constitution, exact largest-remainder allocation, a hard-isolated 12% mobility reserve, VAT-aware three-step TCPL calibration, evidence-gated LTV credit, T6 pace/ROI anomaly monitoring, Meta naming/UTM preflight, and six human-applied automated-rule specifications inside the preserved five-step Gallery navigation. v4.1 adds batch-history trend chips, a 21-column Action-Log rollback ledger, real T6 CSV ingestion, cloud GitHub draft-PR staging, and a Cmd+K command palette. v4.2 adds a deterministic six-SKU TrustBrief fact base, NA/EU persona-specific content generation, Amazon Listing/PDP 6-8s persuasion chains, four independent P0 compliance veto gates, DuckDB audit persistence, KB staging veto enforcement, and three additional MCP tools. v4.3 adds Bayesian Amazon search-term routing, A10 cannibalization downshift, creator NetCVR refund/coupon-leak detox, compliant influencer briefs, SKU S/A/B/C health grading, and honest velocity-only degradation when cost or inventory fields are missing. v4.4 adds geo-DiD true-incrementality evidence, Hill marginal-ROAS budget reallocation, T4 audience freshness locks, click-fraud/listing-hijack defense, and a cross-domain Trigger Hub for deduplicated incident routing and strategic-conflict arbitration. v4.5 adds Entry-C two-stage micro-cost competitor radar, one-shoot 6s/15s/30s multi-cut topology, competitor 1-2 star VoC counter-packs with inventory rerouting, competitor-trademark anti-disparagement vetoes, and an authenticated remote SKILL.md protocol for agent mounting. v4.6 adds an encrypted Web Credential Vault, zero-echo role-masked provider key operations, a budget-fused executable data router, Monid $0 YouTube/Reddit VoC ingestion, transparent EU multi-country cost fanout, and a standalone /tools connector navigator. v3.5 adds the cross-repo AD-Agent staging bridge: `.env` or explicit MCP parameters resolve a local AD-Agent repository, cards are written only inside `staging/`, local 9-field/3-section/50MB prechecks fail closed, `.md` + `.graph.json` + `.manifest.json` artifacts are emitted idempotently, and `AD-Agent/src/kb_audit.py` can be executed with the AD-Agent virtualenv for external audit evidence. Direct writes to `cards/` and traversal are blocked. The web configuration center and the 48-tool MCP server read active values directly; valid edits in either process apply without restart while preserving the v3.1 safety contract for unmeasured funnel metrics, CSV size limits, mixed-currency rejection, and learning-lock/L4 priority ordering.



## v4.6 data-hub and credential-vault loop

v4.6 turns third-party data acquisition into a zero-trust, budget-capped operating surface while preserving deterministic replay fallback:

1. **Web Credential Vault**: `ad_growth/credential_vault.py` encrypts eight provider keys before DuckDB persistence with the `enc:v1:<nonce>:<ciphertext>:<hmac>` envelope, resolves runtime priority `web_vault > env > empty`, and never returns plaintext through HTTP, MCP, SKILL.md, logs, or frontend state.
2. **Role-tiered operations**: Admin can save, verify, and clear keys with at most a last-four mask; Operator and Guest receive readiness state only. Verify probes are hard-pinned to official HTTPS provider endpoints and never accept user-supplied URLs.
3. **Hot reload boundary**: Entry-B Apify, Entry-C ScrapeCreators/TikHub, Data Hub providers, and classifier/multimodal LLM proxy clients resolve keys at call time, so web saves apply without container restart and clearing restores env fallback immediately.
4. **Executable data router**: `data_router.py` implements Discover → Inspect → Run with cache-first zero-cost replay, maxCost `$0` hard lock, shared-pool quota accounting, per-run and daily budget circuit breakers, and transparent DE/GB/FR multi-country cost multiplication.
5. **Monid `$0` social VoC**: YouTube review-video transcripts and Reddit maternal threads flow through PII redaction, six failure clusters, inventory-safe SKU rerouting, and the four P0 compliance gates into three-duration counter-creative packs.
6. **Dual frontend surfaces**: `05 → 数据源路由与密钥保险箱` embeds provider cards, policy controls, quota KPIs, and the VoC console; `/tools` adds the standalone cost calculator, connector filters, EU fanout Inspect drawer, copyable MCP/CLI snippets, and Admin key configuration.
7. **Machine protocol**: `data_hub_mcp_tools.py` adds five read/execute tools including zero-echo `list_provider_credentials_readiness`, bringing the registry from 43 to exactly 48 tools while SKILL.md carries the same budget and no-secret discipline.

## v4.5 live-radar decision-support loop

v4.5 turns competitor reconnaissance into a cost-honest and compliance-safe counter-creative loop while keeping every action read-only:

1. **Entry-C two-stage radar**: `ad_growth/live_radar.py` scans lightweight metadata first, deep-dives only evergreen winners, identifies public co-branded creators, and separates production-equivalent data API cost, measured provider metadata traffic, and estimated LLM token cost in `cost_receipt`.
2. **SSRF-safe provider adapters**: ScrapeCreators `/v1/facebook/adLibrary/search/ads` and TikHub `/api/v1/tiktok/ads/search_ads` are optional live providers with documented pagination and exact response mapping; missing keys, provider failure, or `provider=replay` use the deterministic replay set and mark `provider_used=deterministic_replay`. Real outbound URLs, winner media enrichment, and live landing-page retrieval pass through public-URL, per-hop redirect, and credential-header containment gates.
3. **One-shoot multi-cut topology**: `ad_growth/multi_cut_topology.py` clusters sibling 6s/15s/30s cuts and 9:16/1:1/4:5 placements, then emits a one-set three-duration production pack whose hooks stay within 12 English words and two benefit points.
4. **Competitor VoC直通车**: `ad_growth/voc_miner.py` parses bilingual 1-2 star review CSVs, redacts PII, extracts concise verbatim evidence, maps six failure clusters, reroutes low-inventory primary SKUs to safe fallbacks, and attaches three-duration scripts plus Amazon 6-8s step 3/4 objection neutralizers.
5. **Trademark-safe compliance**: direct competitor trademark disparagement is a hard `BLOCKED_VETO`; category-level pain comparison remains permitted. All generated cuts remain decision support and require human final review.
6. **Remote SKILL.md protocol**: `/skills/momcozy-ad-growth/SKILL.md`, four workflow SOPs, and `/api/v4/skill-manifest` expose the active preset, live runtime context, and exactly 43 MCP tools. Machine discovery accepts session cookies, `X-Skill-Token`, or bearer tokens in headers only; query tokens and secret leakage are rejected.
7. **Frontend and access containment**: `03 品类情报` gains Entry-C radar/topology and VoC secondary panels, `.nav-right` gains a non-navigation `SKILL.md` pill, upload/scan/reset writes are operator/admin heavy POSTs, and MCP expands from 39 to exactly 43 tools.

## v4.4 causal-os decision-support loop

v4.4 turns channel evidence into causal and conflict-aware operating decisions while keeping every action read-only:

1. **geo-DiD truth gate**: `ad_growth/causal_incrementality.py` strips contaminated or non-parallel geo pairs, exposes platform-attribution inflation, refuses to fabricate confidence below three valid pairs, and blocks scaling when brand-keyword crowding-out or organic cannibalization is present.
2. **Hill marginal allocation**: analytic marginal ROAS reallocates only the regular 88% budget matrix. Total budget is unchanged, every channel stays inside ±20%, and the 12% mobility reserve remains untouched.
3. **T4 and B7 defense**: `ad_growth/audience_defense.py` separates RFM operations from LTV strategy, hard-blocks exclusion packs stale for four or more days, freezes stale positive packs, detects the three click-fraud signatures, and routes unauthorized listing hijackers to brand/legal review.
4. **Cross-domain Trigger Hub**: `ad_growth/trigger_hub.py` scans nine engines, folds duplicate symptoms by root cause, orders incidents by compliance, safety/tracking/defense, inventory/margin, then growth, and emits strategic-conflict cards with explicit winning rules.
5. **Modular access**: snapshots persist through `causal_store.py`, orchestration stays in `causal_service.py`, HTTP uses a compact `APIRouter`, and MCP expands from 35 to exactly 39 tools. Upload/reset endpoints require operator/admin roles; summaries remain guest-readable.
6. **Frontend containment**: `01 今日决策` gains three secondary segments and `02 诊断与对账` gains the T4/anti-fraud radar through `static/causal_os.js`; the top navigation remains exactly five items and the zero-gradient split-frontend contract remains binding.

## v4.3-omnichannel decision-support loop

v4.3 connects Amazon PPC, TikTok/affiliate creators, and SKU economics while keeping every recommendation read-only:

1. **Amazon search terms**: `ad_growth/amazon_ppc.py` parses bilingual Search Term Reports, protects low-click high-AOV terms with Bayesian `kappa=20`, routes terms into harvest/expand/negative/observe layers, caps every bid experiment at ±15%, and exposes A10 organic-Top3 cannibalization downshift plus a 3.2x external-traffic planning weight.
2. **Creator detox**: `ad_growth/creator_affiliate.py` computes `NetCVR = CVR × (1 - RFR)`, strips EU VAT before retained contribution, detects deterministic coupon leakage, routes creators into whitelist/watch/detox tiers, caps Spark adjustments at +10%, and generates NA/EU compliant influencer briefs screened by the existing four-gate compliance engine.
3. **SKU health**: `ad_growth/sku_health.py` uses fixed velocity/margin/inventory/reputation weights for S/A/B/C grading. Net margin below 5% or TikTok channel margin below 20% yields `FORBID_PRICE_CUT_USE_GWP`. Missing COGS or inventory fields trigger `DEGRADED_VELOCITY_ONLY`; AD-Growth never fabricates net margin from defaults.
4. **Access and containment**: upload/reset endpoints are operator/admin writes with `.csv` and 10MB validation; summaries and influencer brief generation remain guest-readable. Panels live inside existing secondary segments in `02 诊断与对账` and `04 货盘与排期`, implemented through split `static/omnichannel.js`; the top navigation remains exactly five items.
5. **Agent access**: MCP expands from 31 to exactly 35 tools with `analyze_amazon_search_terms_csv`, `evaluate_creator_affiliate_detox_csv`, `scan_sku_health_sabc_with_degradation`, and `generate_compliant_influencer_brief`.

## v4.2-content trust and compliance loop

v4.2 expands the user base from performance buyers to creative editors, Amazon operators, and legal/compliance reviewers while preserving the five-step top navigation:

1. **TrustBrief fact base**: `ad_growth/content_factory.py` binds the six SKUs to deterministic objective facts. Unknown numeric parameters are omitted rather than invented. NA copy uses FDA-registered/FDA-cleared context, IBCLC-informed support, FTC disclosure, and eligible insurance self-check language; EU copy uses CE/MDR positioning, LFGB/BPA-free language, VAT-transparent pricing, localized disclosure, and no US insurance mechanism.
2. **Content factory**: `/api/v4/content/generate` creates a TrustBrief, three TikTok 3s hooks, four-dimensional ad copy, visual do-not-shoot guidance, and an Amazon Listing/PDP 6-8s persuasion chain. Hooks are hard-capped at 12 English words and two benefit tags. The three maternal personas (`first_time_expecting`, `second_time_working`, `gift_buyer`) produce distinct chains and bullets.
3. **Four independent veto gates**: `/api/v4/compliance/audit` runs G1 fact anchoring, G2 brand tone/privacy, G3 FTC/GDPR disclosure and EU green-claim evidence, and G4 medical/infant escalation. A blocked gate cannot be offset by persuasive quality. Infant or newborn camera presence always requires human final review.
4. **Audit persistence and KB fail-close**: guest users may preview audits but cannot save them; operator/admin `save_audit` or `save_log` writes DuckDB `compliance_audit_logs`. `BLOCKED_VETO` knowledge cards never enter `staging/` and never reach a cloud draft PR.
5. **Workbench containment**: the new content factory and auditor live in secondary Lapis segments inside `03 品类情报`, implemented through split `static/content_compliance.js`; Cmd+K exposes the content factory, compliance auditor, and Listing generation actions.

## v4.1-workbench team operating loop

v4.1 deepens the production workbench without changing the five-step Gallery navigation or the v4.0-prod security boundary:

1. **Meta batch history**: every successful Meta CSV import writes a capped DuckDB batch snapshot. `/api/v4/history-batches` returns the latest twelve batches plus exact latest-batch-vs-previous-batch deltas for Exec ROAS, CEO Halo MER, CEO full CAC, and LPV rate.
2. **21-column Action-Log**: operators can mark each five-part ticket as executed. AD-Growth stores actor, baseline spend/CPA/ROAS, single-variable action, and review state in a strict 21-column ledger. New Meta evidence automatically marks CPA `+20%` or ROAS `-20%` degradation as `ROLLBACK_REQUIRED`; the header exposes a red rollback pill and the ledger exports UTF-8-BOM CSV.
3. **Real T6 ingestion**: `POST /api/v4/t6-upload-csv` accepts UTF-8-BOM/GB18030 Chinese or English pacing CSVs under 10MB. Runtime priority is uploaded T6 CSV, then Meta-derived tracks, then an explicitly labeled demo baseline.
4. **Cloud AD-Agent review bridge**: card delivery prefers a local AD-Agent repository, then a GitHub draft PR into `staging/ad-growth/` when `AD_AGENT_GITHUB_TOKEN` and `AD_AGENT_GITHUB_REPO` are configured, then local fallback staging. Direct `cards/` writes remain hard-blocked.
5. **Cmd+K command palette**: `static/cmdk.js` indexes the five workspaces, secondary tabs, six SKUs, the live parameter schema, operating presets, and high-frequency CSV/report actions with ArrowUp/ArrowDown/Enter/Escape keyboard control.

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
pytest
python app.py
```

Open <http://127.0.0.1:8000>. The project works without an LLM key through a deterministic maternal-domain engine. Add `PROXY_BASE_URL` and `PROXY_API_KEY` to `.env` for live multimodal and classifier inference.

## Repository map

```text
ad_growth/                 core engine package
app.py                     FastAPI war-room server
mcp_server.py              FastMCP server
daily_patrol.py            unattended 5-stage daily patrol CLI
static/index.html          split Gallery/workbench HTML shell
static/warroom.js           core decision workspace logic
static/v4.js                v4/v4.1 operations panels
static/content_compliance.js v4.2 content factory and compliance auditor
static/omnichannel.js     v4.3 omnichannel panels
static/causal_os.js          v4.4 causal, defense and trigger-hub panels
static/live_radar.js         v4.5 Entry-C radar, VoC and skill-protocol panels
static/data_hub.js           v4.6 embedded credential vault and data-router console
static/tools.js              v4.6 standalone /tools navigator and Inspect drawer
static/cmdk.js              Cmd+K command palette
data/maternal_5brands_seed.csv
docs/                      spec, tickets, ADRs, executive deck
tests/                     regression, v3 dual-brain, Meta CSV, runtime-config, scenario-preset, report-exporter and cross-repo bridge, L0 order-reconciliation, daily-patrol, production-security, v4.1 workbench, v4.2 content-compliance, v4.3 omnichannel and v4.4 causal-os, v4.5 live-radar and v4.6 data-hub contract tests
```


## Daily patrol

Run one full unattended patrol without sending webhook traffic:

```bash
python daily_patrol.py \
  --meta-csv data/sample_meta_ads_manager_en.csv \
  --orders-csv data/sample_shopify_orders_healthy.csv \
  --dry-run
```

Useful flags: `--source seed_csv|csv_file|apify_live`, `--preset daily_steady|peak_promo_scale|tiktok_profit_defense` (temporary for that patrol), `--fail-on-p0-halt`, `--skip-notify`, `--report-path`, and `--json-summary-out`. Exit codes are `0` success, `1` fatal validation/execution error, and `2` completed patrol with active L0 P0-HALT when `--fail-on-p0-halt` is set. `.github/workflows/daily_patrol.yml` runs daily at 09:00 Beijing Time and uploads report artifacts for 30 days.

## MCP configuration

```json
{
  "mcpServers": {
    "momcozy-ad-growth": {
      "command": "python",
      "args": ["/absolute/path/to/AD-Growth/mcp_server.py"]
    }
  }
}
```

## Security

Never commit API keys or webhook secrets. `.env` is ignored by Git.

## Tencent Cloud Docker production quickstart (v4.6 data-hub on v4.0-prod base)

Private-by-default deployment for the internal team plus invited guests. Auth is **off** in local development (all historical tests pass unchanged) and forced **on** in production.

```bash
cp .env.prod.example .env.prod
openssl rand -hex 32   # paste into SESSION_SECRET, then edit accounts in AUTH_USERS_JSON
mkdir -p runtime_data && chown -R 10001:10001 runtime_data   # bind mount must be writable by the in-container non-root user
docker compose --env-file .env.prod up -d --build ad-growth   # host-nginx mode: binds 127.0.0.1:8100 only
curl -s http://127.0.0.1:8100/healthz
```

Two edge modes: host-nginx (default; the container publishes loopback only and the host nginx terminates TLS) and standalone Caddy (`--profile caddy-edge`, binds 80/443 with automatic HTTPS when nothing else owns those ports). Either way the app always runs `uvicorn --workers 1` (embedded DuckDB write safety, ADR-008) as a non-root user.

Production acceptance checklist: (1) incognito `/` redirects to the `/login` gallery page and `/api/runtime-config` returns 401; (2) guest login reads the full workspace but writes return 403; (3) `/api/inspect-media` rejects `/etc/passwd` and `http://169.254.0.23/latest/meta-data/` with 400; (4) schedule `deploy/backup_duckdb.sh` in the host crontab for daily DuckDB snapshots (14-day retention).
