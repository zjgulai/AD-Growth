---
title: ADR-004 Longevity-Weighted White-Space Scoring
doc_type: architecture
module: ad-growth
topic: whitespace-scoring
status: stable
created: 2026-12-11
updated: 2026-12-11
owner: self
source: human+ai
---

# ADR-004: Longevity-Weighted White-Space Scoring

- Status: Accepted
- Decision: Weight ads by `ln(days_active + 1) * sqrt(variant_count)` and rank opportunity cells by competitor weight multiplied by Momcozy under-indexing.
- Consequences: Short-lived test noise is reduced and proven competitor profit zones become actionable counter-targets.
