---
title: ADR-013 NA EU Trust Content and P0 Veto Gate
doc_type: architecture
module: ad-growth
topic: content-compliance
status: stable
created: 2026-12-12
updated: 2026-12-12
owner: self
source: human+ai
---

# ADR-013: NA/EU Trust Content Factory and Four Independent P0 Compliance Vetoes

- Status: Accepted
- Decision: add a deterministic `TrustBrief` fact base and NA/EU content factory for the six maternal SKUs, then route every generated or manually pasted creative asset through four independent P0 compliance gates before any KB staging, GitHub draft PR, or team-facing audit persistence.
- Consequences: content generation becomes auditable and market-aware, but machine output remains preliminary reference material. A passing machine screen is not authorization to publish.

## Context

Momcozy content operations span performance buyers, creative editors, Amazon operators, and legal/compliance reviewers. NA and EU creative cannot share the same regulatory, insurance, pricing, disclosure, or environmental-claim assumptions. Prior versions already warned against medical claims, but enforcement was not serial, machine-checkable, or linked to knowledge staging.

## Decision details

1. **TrustBrief fact base**: `ad_growth/content_factory.py` owns deterministic SKU facts. Unverified numeric fields are omitted rather than invented. NA output uses FDA-registered/FDA-cleared context, IBCLC-informed support, FTC disclosure, and eligible insurance self-check language. EU output uses CE/MDR positioning, LFGB/BPA-free material language, VAT-transparent pricing, localized disclosure, and never imports US insurance mechanisms.
2. **Content package**: one generation call produces a TrustBrief, three TikTok 3-second hooks, four-dimensional paid-ad copy, visual do-not-shoot boundaries, and an Amazon Listing/PDP 6-8 second persuasion chain with interruption questions, a three-part title, and five bullet slots. English hooks are hard-capped at 12 words and two benefit tags.
3. **Four serial veto gates**: `ad_growth/compliance_gate.py` evaluates G1 factual anchoring, G2 empathy/authenticity/focus/privacy, G3 FTC/GDPR disclosure and EU green-claim evidence, and G4 medical lexicon plus infant-camera escalation. Any `BLOCKED` gate produces `BLOCKED_VETO` regardless of other scores. When no gate is blocked, infant/newborn camera presence produces `HUMAN_FINAL_REVIEW_REQUIRED`, never an automatic pass.
4. **Persistence and RBAC**: audit preview is available to guests because it is read-only compute. `save_audit` or `save_log` writes are operator/admin operations enforced at runtime and persisted in DuckDB `compliance_audit_logs` under `DB_WRITE_LOCK`.
5. **Knowledge bridge fail-closed**: AD-Agent staging and cloud GitHub draft-PR dispatch audit the generated Markdown first. `BLOCKED_VETO` returns `blocked_by_compliance_veto` before local disk writes or GitHub API mutation.

## Non-goals

- The gates do not provide legal advice.
- The gates do not replace platform policy review or human final approval.
- The content factory does not write to TikTok, Meta, Amazon, or any ad account.

## Validation contract

`tests/test_step16_v42_content_compliance.py` covers medical/FDA vetoes, EU insurance/greenwashing vetoes, infant mandatory review, mom-shaming and UGC disclosure behavior, hook format limits, persona differentiation, KB staging blocking, RBAC persistence, exactly 31 MCP tools, and the five-step/split-frontend/zero-gradient visual contract.
