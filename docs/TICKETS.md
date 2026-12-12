---
title: AD-Growth Execution Tickets
doc_type: workflow
module: ad-growth
topic: execution-tickets
status: stable
created: 2026-12-11
updated: 2026-12-12
owner: self
source: human+ai
---

# Sprint Execution Tickets

| Ticket | Priority | Module | Deliverable | Status |
| --- | --- | --- | --- | --- |
| AG-101 | P0 | `ad_growth/schema.py` | 16-dimension maternal Pydantic schema | Done |
| AG-102 | P0 | `ad_growth/ingestors.py` | CSV mapper, Apify adapter, LP inspector | Done |
| AG-103 | P0 | `ad_growth/classifier.py` | Async proxy engine, dedup, deterministic fallback | Done |
| AG-104 | P0 | `ad_growth/storage.py` | DuckDB OLAP, white-space matrix, counter brief | Done |
| AG-105 | P0 | `app.py`, `static/index.html` | Local web war-room | Done |
| AG-106 | P1 | `mcp_server.py` | FastMCP tools | Done |
| AG-201 | P0 | `tests/`, `.github/workflows/ci.yml` | Pytest and CI guardrails | Done |
| AG-202 | P0 | `ad_growth/multimodal.py` | FFmpeg keyframes, ASR hook, vision cache | Done |
| AG-203 | P1 | `ad_growth/notifier.py` | Signed Feishu and DingTalk cards | Done |
| AG-301 | P0 | `ad_growth/economics.py` | SKU economics registry, CEO redlines, dual-caliber lens | Done |
| AG-302 | P0 | `ad_growth/decision_engine.py` | G0-G8 diagnostics, TCPL 80/20 slots, eight-gate tickets | Done |
| AG-303 | P0 | `ad_growth/category_streamer.py` | SSE real-time category streaming engine | Done |
| AG-304 | P0 | `static/index.html` | Dual-brain war-room UI and live category matrix | Done |
| AG-305 | P1 | `ad_growth/kb_bridge.py`, `mcp_server.py` | Nine-field staging bridge and 10 MCP tools | Done |
| AG-401 | P0 | `ad_growth/meta_csv_parser.py` | Bilingual Meta CSV parser, currency/mixed-currency gate, summary stripping, By-Day aggregation, unknown-metric preservation | Done |
| AG-402 | P0 | `ad_growth/storage.py` | Meta performance persistence and historical peak CTR | Done |
| AG-403 | P0 | `ad_growth/decision_engine.py` | Complete G5-G6 branches including stop-loss, LPV drop, and weak 3s hook | Done |
| AG-404 | P0 | `app.py`, `static/index.html` | Meta CSV upload, mapping audit banner, samples, funnel pills | Done |
| AG-405 | P1 | `mcp_server.py`, `tests/test_step5_meta_csv_ingestor.py` | Eleventh MCP tool and bilingual CSV regression tests | Done |
| AG-501 | P0 | `ad_growth/runtime_config.py` | DuckDB-backed live runtime parameter and SKU configuration center | Done |
| AG-502 | P0 | `ad_growth/economics.py`, `ad_growth/decision_engine.py` | Dynamic CEO/OGSM/TCPL/G0-G8 thresholds with v3.1 safety ordering preserved | Done |
| AG-503 | P0 | `ad_growth/meta_csv_parser.py`, `ad_growth/classifier.py`, `ad_growth/category_streamer.py` | Live FX, evergreen, deduplication, and stream pacing parameter binding | Done |
| AG-504 | P0 | `app.py`, `static/index.html` | Four-workspace glass war-room, drag-and-drop CSV, slide-over inspector, config UI | Done |
| AG-505 | P1 | `tests/test_step6_runtime_config.py` | Runtime persistence, validation, live recalculation, dynamic FX, and frontend safety tests | Done |
| AG-601 | P1 | `mcp_server.py`, `ad_growth/runtime_config.py` | Thirteen-tool MCP runtime governance, dry-run audit, and cross-process hot reload | Done |
| AG-701 | P0 | `ad_growth/runtime_config.py`, `ad_growth/parameter_schema.py` | Three built-in maternal scenario presets, custom preset CRUD, SKU-preservation invariant, DuckDB persistence and hot sync | Done |
| AG-702 | P0 | `app.py`, `mcp_server.py` | Scenario preset REST endpoints and 17-tool MCP governance surface | Done |
| AG-703 | P0 | `static/index.html`, `static/warroom.css`, `static/warroom.js` | Preset card wall, active-scenario header pill, custom save/delete workflow in split frontend architecture | Done |
| AG-704 | P1 | `tests/test_step7_presets.py` | Built-in switching, inventory preservation, custom preset CRUD, validation, MCP end-to-end regression tests | Done |
| AG-801 | P0 | `ad_growth/report_exporter.py` | Zero-CDN standalone A4 executive weekly snapshot with six executive modules and unmeasured-funnel preservation | Done |
| AG-802 | P0 | `app.py`, `mcp_server.py` | Weekly report preview/download API and 18-tool MCP export governance | Done |
| AG-803 | P0 | `static/index.html`, `static/warroom.js` | Header report export, sidebar offline download, current SKU/channel/budget/P0 state propagation | Done |
| AG-804 | P1 | `tests/test_step8_report_exporter.py` | Print-style, zero-CDN, file-export, suffix-validation, MCP, and unmeasured-funnel regression tests | Done |
| AG-901 | P0 | `ad_growth/config.py`, `.env.example` | Cross-repo AD-Agent environment contract and local fallback configuration | Done |
| AG-902 | P0 | `ad_growth/kb_bridge.py` | Staging-only hard guardrail, 9-field fail-closed precheck, idempotent card/ontology/manifest delivery, external kb_audit evidence | Done |
| AG-903 | P0 | `app.py`, `mcp_server.py` | Bridge status API, dry-run/audit-aware proposal API, and 19-tool MCP governance surface | Done |
| AG-904 | P1 | `tests/test_step9_cross_repo_kb_bridge.py` | Mock cross-repo audit success/failure, idempotency, cards/ traversal blocking, and MCP end-to-end regression tests | Done |
| AG-1001 | P0 | `ad_growth/order_reconciler.py`, `ad_growth/storage.py` | Shopify/Amazon bilingual parsing, order dedup, cancellation stripping, UTM scope, exact G2 discrepancy, DuckDB persistence | Done |
| AG-1002 | P0 | `app.py`, `mcp_server.py`, `ad_growth/report_exporter.py` | Order upload/status/reset/sample APIs, 20-tool MCP reconciliation, live L0 propagation into diagnosis and reports | Done |
| AG-1003 | P0 | `static/index.html`, `static/warroom.js` | L0 G2 upload/dropzone/samples/reset, reconciliation status pill and diagnosis summary | Done |
| AG-1004 | P1 | `tests/test_step10_l0_order_reconciliation.py` | Healthy, over-report P0, Amazon Chinese under-report P0, and MCP persistence/reset regression tests | Done |
| AG-1101 | P0 | `daily_patrol.py` | Five-stage unattended patrol CLI, temporary preset snapshot/restore, fail-closed CSV validation, JSON summary and exit-code contract | Done |
| AG-1102 | P0 | `ad_growth/notifier.py`, `ad_growth/storage.py` | Dual-brain L0/G0-G8/preset alert cards and dynamic evergreen winner threshold | Done |
| AG-1103 | P0 | `.github/workflows/daily_patrol.yml` | Daily 09:00 BJT scheduled workflow, manual inputs, artifact retention and serialized execution | Done |
| AG-1104 | P1 | `tests/test_step11_daily_patrol.py` | Healthy patrol, P0 exit code 2, usage-error exit code 1, fatal input, preset restore, dynamic evergreen and workflow contract tests | Done |
| AG-1201 | P0 | `static/index.html`, `static/warroom.css`, `static/warroom.js` | v3.8 Apple Gallery × Lapis five-workspace decision interface ported into split frontend architecture | Done |
| AG-1202 | P0 | `static/warroom.js` | XSS-safe dynamic handlers, unmeasured funnel semantics, dry-run webhook preview, dynamic evergreen threshold and mutation error handling | Done |
| AG-1203 | P0 | `docs/DESIGN_SYSTEM_v3_8.md` | Formal v3.8 gallery design-system constitution with accessibility and engineering boundaries | Done |
| AG-1204 | P1 | `tests/test_step12_v38_gallery_ui.py` | Design-token, split-architecture, API-parity, mobile-navigation, XSS and unmeasured-metric contract tests | Done |

| AG-1301 | P0 | `ad_growth/budget_constitution.py` | NA/EU budget constitution, VAT-aware TCPL calibration, T6 dual-track monitor | Done |
| AG-1302 | P0 | `ad_growth/meta_preflight.py` | Three-layer naming, dynamic UTM preflight, six TCPL rule specifications | Done |
| AG-1303 | P0 | `app.py`, `mcp_server.py` | Five v4 API paths and 24-tool MCP governance surface without v3 safety regressions | Done |
| AG-1304 | P0 | `static/index.html`, `static/v4.js`, `tests/test_step13_v40_budget_preflight.py` | Split frontend containment, explicit demo data labeling, API and architecture regression tests | Done |
| AG-1401 | P0 | `ad_growth/security.py`, `ad_growth/db_lock.py` | Zero-dependency HMAC session auth, three-role RBAC with expiring guests, sliding-window rate limiting, SSRF/LFI guard, DuckDB write lock | Done |
| AG-1402 | P0 | `app.py`, `ad_growth/multimodal.py`, `ad_growth/ingestors.py`, `ad_growth/storage.py`, `ad_growth/runtime_config.py` | Global auth middleware, /healthz probe, security headers, safe_fetch_bytes adoption, write-lock integration | Done |
| AG-1403 | P0 | `static/login.html`, `static/index.html`, `static/warroom.js` | Apple gallery login page, nav-right role capsule and logout, guest write-control hiding | Done |
| AG-1404 | P0 | `Dockerfile`, `docker-compose.yml`, `Caddyfile`, `.env.prod.example`, `deploy/backup_duckdb.sh` | Single-worker non-root container, host-nginx/caddy-edge dual-mode delivery, SSE flush config, 14-day backup | Done |
| AG-1405 | P1 | `tests/test_step14_prod_security.py` | Fourteen production security, RBAC, rate-limit, SSRF/LFI, write-lock, design and container contract tests | Done |
| AG-1501 | P0 | `ad_growth/storage.py`, `ad_growth/action_log.py` | Meta batch snapshots, exact trend deltas, strict 21-column action ledger and automatic rollback review | Done |
| AG-1502 | P0 | `ad_growth/budget_constitution.py`, `app.py` | Real T6 CSV ingestion, Meta-derived fallback, explicit demo baseline, upload/reset/sample APIs | Done |
| AG-1503 | P0 | `ad_growth/kb_bridge.py`, `ad_growth/config.py`, `.env.prod.example` | Local/cloud/local-fallback AD-Agent draft-PR priority bridge with staging-only guardrail | Done |
| AG-1504 | P0 | `static/index.html`, `static/warroom.js`, `static/v4.js`, `static/cmdk.js` | KPI trend chips, rollback pill, ticket execution buttons, Action-Log UI, T6 controls and full Cmd+K palette | Done |
| AG-1505 | P1 | `tests/test_step15_v41_workbench.py` | Ten v4.1 acceptance tests covering trends, rollback CSV, T6 fallback, cloud PR mock, RBAC, caps, MCP, frontend and concurrent writes | Done |
| AG-1601 | P0 | `ad_growth/content_factory.py` | Six-SKU TrustBrief fact base, NA/EU hooks, 4D ad copy, persona-specific Amazon 6-8s persuasion chains | Done |
| AG-1602 | P0 | `ad_growth/compliance_gate.py` | Four independent P0 veto gates with medical/FDA, EU mismatch, greenwashing, mom-shaming, disclosure and infant escalation | Done |
| AG-1603 | P0 | `app.py`, `ad_growth/storage.py`, `ad_growth/security.py`, `ad_growth/kb_bridge.py` | Compliance audit APIs, DuckDB audit logs, mixed preview/save RBAC and KB staging fail-close integration | Done |
| AG-1604 | P0 | `static/index.html`, `static/content_compliance.js`, `static/warroom.css`, `static/cmdk.js` | 03 category secondary segments, content factory UI, compliance auditor, audit logs and Cmd+K entries | Done |
| AG-1605 | P1 | `tests/test_step16_v42_content_compliance.py`, `mcp_server.py` | Ten v4.2 acceptance tests and exact 31-tool MCP expansion | Done |
| AG-1701 | P0 | `ad_growth/amazon_ppc.py`, `data/sample_amazon_search_terms_14d.csv` | Bilingual Amazon search-term parser, Bayesian kappa=20 four-layer routing, brand bid-max and A10 Top3 downshift | Done |
| AG-1702 | P0 | `ad_growth/creator_affiliate.py`, `data/sample_tiktok_creators_detox.csv` | NetCVR refund detox, VAT-aware contribution, coupon-leak detection, three-tier creator routing and compliant briefs | Done |
| AG-1703 | P0 | `ad_growth/sku_health.py`, `data/sample_sku_health_full.csv`, `data/sample_sku_health_partial_no_cogs.csv` | Fixed-weight S/A/B/C health grading, GWP price-cut discipline and honest velocity-only degradation | Done |
| AG-1704 | P0 | `app.py`, `ad_growth/storage.py`, `ad_growth/security.py`, `ad_growth/omnichannel_service.py` | DuckDB snapshots, upload/summary/reset/sample/brief APIs, RBAC, 10MB upload and heavy rate-limit integration | Done |
| AG-1705 | P0 | `static/index.html`, `static/omnichannel.js`, `static/v4.js`, `static/cmdk.js`, `static/warroom.css` | 02/04 secondary omnichannel panels, overflow-safe tables, Cmd+K registration and five-step navigation preservation | Done |
| AG-1706 | P1 | `tests/test_step17_v43_omnichannel.py`, `mcp_server.py` | Ten v4.3 acceptance tests and exact 35-tool MCP expansion | Done |
