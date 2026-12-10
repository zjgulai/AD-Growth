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
