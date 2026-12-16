---
title: ADR-020 Tri-Key Live Autopilot (Exa / Monid / TikHub)
doc_type: architecture
module: ad-growth
topic: tri-key-live-autopilot
status: stable
created: 2026-12-16
updated: 2026-12-16
owner: self
source: human+ai
---

# ADR-020: Tri-Key Live Autopilot with Exa, Monid, and TikHub

- Status: Accepted
- Decision: v4.9.0-live-autopilot expands the credential vault to nine keys, adds a reversible paid-wallet policy guard, and wires Exa, Monid, and TikHub adapters into the existing Data Hub, Brand Guard, and Competitor Aff panels plus three new EMG-MCP tools (55 to 58) without adding navigation or weakening v4.8.1-craft visual quality gates.
- Consequences: live searches spend real provider balances only when admin enables the wallet, zero-lock is off, and per-run/daily caps allow it. Failed or non-2xx Monid responses charge zero and never poison cache. All live results are slot-scoped and cached with source metadata; replay and sample modes remain clearly non-live.

## Context

The v4.8.1-craft baseline already provides an encrypted 8-key vault, a budgeted data router, Brand Guard, and Competitor Aff. Manual verification against the providers showed: Exa has no documented free verification endpoint and `extras.links` is only valid in `auto` mode; Monid's `COMPLETED` lifecycle does not guarantee an upstream 2xx response, so billing guards need two status checks; TikHub's YouTube video detail path is `/api/v1/youtube/web_v2/get_video_info_v2`, not the older path in the brief.

## Decision details

1. **Pinned adapters and transport**: `exa_client.py`, `monid_client.py`, and `tikhub_client.py` isolate HTTP contracts and stay under their line caps. Every call uses pinned HTTPS hosts, controlled timeouts, `follow_redirects=False`, and response byte limits. Third-party URLs are validated with `validate_public_http_url()` before any follow-up network unwrap.
2. **Zero-echo vault**: `EXA_API_KEY` joins the existing eight keys with pinned hosts `api.exa.ai` and `mcp.exa.ai`. Default verification performs local format checks only; the paid probe is an explicit admin action gated by wallet policy and budget, recorded in the ledger.
3. **Reversible wallet guard**: `allow_monid_paid_wallet` is stored in global `data_hub_policy` with default false and an idempotent migration. `max_cost_zero_lock` overrides it. The guard applies to all three paid sources so none can enter through a free or zero-estimate path.
4. **Cache and slot boundaries**: v4.9 connectors use `scoped_cache_key` with slot, connector, and request parameters and store rows plus evidence metadata. Cache hits are `$0` and return the stored live provider mode. Business snapshots use the active workspace slot; vault, policy, and ledger stay on the root database.
5. **Honest upstream states**: Monid charges only on `COMPLETED` plus 2xx `providerResponse.httpStatus` plus non-empty output; otherwise cost is `$0.00`, cache is untouched, and the error is actionable. TikHub reports only public play counts and engagement, never unverifiable completion rates.
6. **Contained UI and MCP growth**: the UI adds the ninth key card, wallet toggle, engine readiness pills, cancellable progress, and cost receipts inside existing panels. The five primary nav links and secondary tab structure are unchanged. Three new MCP tools carry complete annotations and async handoff; existing 55 tool contracts stay untouched.

## Non-goals

- No real paid calls in tests, no production deployment from the coding session, and no new provider beyond the three named.
- No new primary or secondary navigation, no redesign of historical panels, and no change to existing 55 MCP tool signatures.
- No claim of completion-rate verification or creator authenticity from public TikHub metrics.
- No automatic purchase or billing reconciliation against provider invoices; Exa `costDollars` is an estimate receipt.

## Validation contract

`tests/test_step24_v49_live_autopilot.py` covers the 9-key vault, Exa payload and cost receipting, paid-wallet reversibility and caps, Monid dual-status zero-charge guard, Brand Guard slot isolation, TikHub description extraction, scoped cache deduplication, 58 MCP tool annotations and async handoff, and UI/line-limit regression gates.
