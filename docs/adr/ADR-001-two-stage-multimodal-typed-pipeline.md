---
title: ADR-001 Two-Stage Multimodal Typed Pipeline
doc_type: architecture
module: ad-growth
topic: multimodal-pipeline
status: stable
created: 2026-12-11
updated: 2026-12-11
owner: self
source: human+ai
---

# ADR-001: Two-Stage Multimodal Typed Pipeline

- Status: Accepted
- Decision: Compress raw visual and audio evidence into a short factual digest, then run high-concurrency strict classification.
- Consequences: Lower token cost, deterministic reruns, cacheable media analysis, and a clean separation between perception and judgment.
