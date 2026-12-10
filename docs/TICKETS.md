---
title: AD-Growth v2.1 Execution Tickets
doc_type: workflow
module: ad-growth
topic: execution-tickets
status: stable
created: 2026-12-11
updated: 2026-12-11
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
