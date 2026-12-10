---
title: AD-Growth v2.1 Technical Specification
doc_type: architecture
module: ad-growth
topic: technical-specification
status: stable
created: 2026-12-11
updated: 2026-12-11
owner: self
source: human+ai
---

# AD-Growth v2.1 Technical Specification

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

## v3.0 safety contract

The v3.0 system produces decision support, not autonomous ad-account writes. Any actual campaign write operation requires explicit human approval and independent account-platform verification.
