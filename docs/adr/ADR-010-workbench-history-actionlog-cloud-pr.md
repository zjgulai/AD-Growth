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
- Decision: Persist Meta batch snapshots for latest-batch-vs-previous-batch trends, record executed tickets in a 21-column action log with deterministic CPA/ROAS rollback review, prioritize uploaded T6 CSV over Meta-derived and demo baselines, and support cloud GitHub draft-PR staging while keeping local staging guardrails.
- Consequences: Team actions become auditable, rollback decisions are evidence-based, T6 stops masquerading demo data as production telemetry, and cross-repo review can operate without a shared local filesystem. Demo monitoring data remains explicitly labeled.


## ADR-010: Meta performance batch snapshots

- Decision: persist every accepted Meta CSV import as an immutable batch snapshot, retain the newest thirty rows, and compute deltas only between the newest two chronologically ordered rows.
- Rationale: operators need evidence of direction after a CSV import without turning the primary live ad table into a temporal audit store.

## ADR-011: 21-column Action-Log and deterministic rollback review

- Decision: record executed ticket actions with the actor and baseline spend/CPA/ROAS, then evaluate pending rows when later Meta performance arrives. CPA `+20%` or ROAS `-20%` is `ROLLBACK_REQUIRED`; all other evaluated rows are `PASSED`.
- Rationale: rollback is a financial guardrail and must be deterministic, auditable, exportable, and independent of LLM judgment.

## ADR-012: Real T6 evidence and cloud draft-PR staging

- Decision: T6 monitoring uses uploaded pacing CSV first, Meta-derived tracks second, and explicitly labeled demo data last. AD-Agent card delivery uses a connected local repository first, cloud GitHub draft PR second, and local fallback staging last.
- Rationale: demo telemetry must never masquerade as production evidence, and cross-repository human review must work both on a shared workstation and in cloud deployment.
