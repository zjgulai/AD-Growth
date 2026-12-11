---
title: ADR-005 NA/EU Dual-Track Finance and VAT
doc_type: architecture
module: ad-growth
topic: dual-track-finance
status: stable
created: 2026-12-11
updated: 2026-12-11
owner: self
source: human+ai
---

# ADR-005: NA/EU Dual-Track Finance and VAT

- Status: Accepted
- Decision: Treat NA and EU as separate financial planning tracks. EU TCPL calibration strips VAT-OSS before refund and margin calculations; NA uses pre-tax USD pricing. VAT rates, FX assumptions, LTV evidence, and demo monitoring data must be explicit inputs or labeled assumptions.
- Consequences: EU unit economics are not systematically overstated by tax-inclusive revenue. Operators can compare market-specific TCPL ceilings without mixing currencies or compliance regimes. LTV credit remains inert unless independently evidenced by `LTV/CAC >= 3.0`.
