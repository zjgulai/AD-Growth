---
title: ADR-006 Five-Step Gallery Navigation Containment
doc_type: architecture
module: ad-growth
topic: gallery-navigation
status: stable
created: 2026-12-11
updated: 2026-12-11
owner: self
source: human+ai
---

# ADR-006: Five-Step Gallery Navigation Containment

- Status: Accepted
- Decision: Preserve the v3.8 five-step top-level navigation exactly. v4.0 budget, TCPL, T6, and Meta pre-flight capabilities are contained in Lapis secondary segmented controls inside `02 诊断与对账` and `04 货盘与排期`.
- Consequences: The operating workflow remains stable and mobile navigation remains visible. Feature growth does not create top-level navigation entropy, neon styling, or a return to the pre-v3.8 dark control-room model.
