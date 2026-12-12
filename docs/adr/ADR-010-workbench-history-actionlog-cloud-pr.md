---
title: ADR-010 Workbench History ActionLog Cloud PR
doc_type: architecture
module: ad-growth
topic: workbench-governance
status: stable
created: 2026-12-12
updated: 2026-12-12
owner: self
source: human+ai
---

# ADR-010/011/012: Workbench History, Action-Log, Real T6 and Cloud PR

- Status: Accepted
- Decision: Persist Meta batch snapshots for week-over-week trends, record executed tickets in a 21-column action log with deterministic CPA/ROAS rollback review, prioritize uploaded T6 CSV over Meta-derived and demo baselines, and support cloud GitHub draft-PR staging while keeping local staging guardrails.
- Consequences: Team actions become auditable, rollback decisions are evidence-based, T6 stops masquerading demo data as production telemetry, and cross-repo review can operate without a shared local filesystem. Demo monitoring data remains explicitly labeled.
