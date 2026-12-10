---
title: ADR-003 Embedded DuckDB OLAP
doc_type: architecture
module: ad-growth
topic: duckdb-olap
status: stable
created: 2026-12-11
updated: 2026-12-11
owner: self
source: human+ai
---

# ADR-003: Embedded DuckDB OLAP

- Status: Accepted
- Decision: Persist classified ads and batch telemetry in a single-file DuckDB database.
- Consequences: Fast local analytical pivots with no external database container; the same file can be shared by FastAPI and FastMCP processes.
