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

## v3.0 safety contract

The v3.0 system produces decision support, not autonomous ad-account writes. Any actual campaign write operation requires explicit human approval and independent account-platform verification.
