---
title: ADR-002 Proxy Gateway and Zero-Key Fallback
doc_type: architecture
module: ad-growth
topic: proxy-gateway
status: stable
created: 2026-12-11
updated: 2026-12-11
owner: self
source: human+ai
---

# ADR-002: Proxy Gateway and Zero-Key Fallback

- Status: Accepted
- Decision: Route live model calls through an OpenAI-compatible proxy and provide a deterministic maternal-domain fallback when no key is configured.
- Consequences: No vendor lock-in; CI and demos remain reproducible without secrets.
