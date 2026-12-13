"""Four canonical v4.5 MCP tools, registered through a two-line composition hook."""
from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
import sys
from typing import Any

from ad_growth.live_radar import _REPLAY_ADS, run_entry_c_two_stage_radar
from ad_growth.live_radar_store import clear_competitor_voc_snapshot, load_competitor_voc_snapshot, save_competitor_voc_snapshot
from ad_growth.multi_cut_topology import analyze_multi_cut_topology, build_one_shoot_three_cuts_pack
from ad_growth.skill_protocol import export_agent_skill_md_bundle as export_skill_bundle
from ad_growth.voc_miner import MAX_VOC_CSV_BYTES, parse_competitor_reviews_csv

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
VOC_SAMPLE = "sample_competitor_reviews_1_2_star.csv"


def _json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, allow_nan=False)


def _read_local_csv(csv_path: str, max_bytes: int, label: str, csv_text: str = "") -> tuple[bytes, str, str]:
    if str(csv_text or "").strip():
        raw = str(csv_text).encode("utf-8")
        if len(raw) > max_bytes:
            raise ValueError(f"{label} CSV exceeds the 10MB safety limit")
        return raw, "inline_mcp_payload.csv", "mcp_csv_text"
    target = Path(csv_path).expanduser().resolve()
    if target.suffix.lower() != ".csv":
        raise ValueError(f"{label} only accepts .csv files")
    if not target.is_file():
        raise ValueError(f"{label} CSV file not found: {target}")
    if target.stat().st_size > max_bytes:
        raise ValueError(f"{label} CSV exceeds the 10MB safety limit")
    return target.read_bytes(), target.name, "mcp_csv_path"


def _run_async(coro: Any) -> Any:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    box: dict[str, Any] = {}
    def runner() -> None:
        try:
            box["result"] = asyncio.run(coro)
        except Exception as exc:
            box["error"] = exc
    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    return box.get("result")


def _filter_voc_market(result: dict[str, Any], market: str) -> dict[str, Any]:
    market = (market or "NA").upper()
    if market not in {"NA", "EU"}:
        raise ValueError("market must be NA or EU")
    out = dict(result)
    out["reviews"] = [row for row in result.get("reviews", []) if row.get("market") == market]
    out["counter_packs"] = [row for row in result.get("counter_packs", []) if row.get("market") == market]
    cluster_counts: dict[str, int] = {}
    for row in out["reviews"]:
        key = str(row.get("failure_cluster") or "UNMAPPED_NEGATIVE_FRICTION")
        cluster_counts[key] = cluster_counts.get(key, 0) + 1
    summary = dict(result.get("summary") or {})
    summary.update({
        "negative_review_count": len(out["reviews"]),
        "competitor_count": len({row.get("competitor") for row in out["reviews"]}),
        "markets": sorted({row.get("market") for row in out["reviews"]}),
        "failure_cluster_counts": cluster_counts,
    })
    out["summary"] = summary
    out["requested_market"] = market
    return out


def register_live_radar_mcp_tools(mcp: Any, store: Any) -> dict[str, Any]:
    """Register four v4.5 tools and return their direct Python callables for tests/composition."""

    def active_store() -> Any:
        module = sys.modules.get("mcp_server")
        return getattr(module, "store", store) if module is not None else store

    @mcp.tool()
    def run_entry_c_micro_cent_radar(
        competitor_domain_or_brand: str = "eufy.com",
        market: str = "NA",
        provider: str = "auto",
        max_ads: int = 120,
    ) -> str:
        """Run Entry-C two-stage competitor radar with SSRF guard, transparent API/LLM cost receipt and evergreen-only deep dives."""
        try:
            result = _run_async(run_entry_c_two_stage_radar(
                active_store(),
                competitor_domain_or_brand=competitor_domain_or_brand,
                market=market,
                provider=provider,
                max_ads=max_ads,
                persist_winners=False,
            ))
            result["status"] = "ok"
            return _json(result)
        except (ValueError, RuntimeError) as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def build_one_shoot_three_cuts_production_pack(
        sku_code: str = "M9",
        market: str = "NA",
        persona_slice: str = "second_time_working",
        pain_cluster: str = "cold_shield_heating",
        competitor: str = "Eufy",
    ) -> str:
        """Cluster one-shoot 6s/15s/30s sibling cuts and generate a compliant three-duration counter production pack."""
        try:
            topology = analyze_multi_cut_topology(list(_REPLAY_ADS))
            pack = build_one_shoot_three_cuts_pack(
                sku_code=sku_code,
                market=market,
                persona_slice=persona_slice,
                pain_cluster=pain_cluster,
                competitor=competitor,
            )
            return _json({"status": "ok", "topology": topology, "counter_production_pack": pack, "auto_write_allowed": False})
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def mine_competitor_negative_reviews_to_counter_pack(csv_path: str = "", market: str = "NA", channel: str = "shopify_dtc", reset: bool = False, csv_text: str = "") -> str:
        """Mine competitor 1-2 star reviews, strip PII, reroute low-inventory SKUs and return compliant VoC counter packs."""
        try:
            active = active_store()
            if reset:
                clear_competitor_voc_snapshot(active)
            if csv_path or csv_text.strip():
                raw, filename, mode = _read_local_csv(csv_path, MAX_VOC_CSV_BYTES, "competitor VoC", csv_text)
                result = parse_competitor_reviews_csv(raw, filename=filename, channel=channel)
                save_competitor_voc_snapshot(active, result, filename=filename)
                result["status"] = "ok"
                result["data_source_mode"] = mode
                result["source_filename"] = filename
                result["channel"] = channel
                return _json(_filter_voc_market(result, market))
            result, meta = load_competitor_voc_snapshot(active)
            if result:
                result["status"] = "ok"
                result["data_source_mode"] = "persisted_snapshot"
                result["persisted_meta"] = meta or {}
                result["channel"] = channel
                return _json(_filter_voc_market(result, market))
            result = parse_competitor_reviews_csv((DATA_DIR / VOC_SAMPLE).read_bytes(), filename=VOC_SAMPLE)
            result["status"] = "ok"
            result["data_source_mode"] = "sample_builtin"
            result["source_filename"] = VOC_SAMPLE
            result["channel"] = channel
            return _json(_filter_voc_market(result, market))
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    @mcp.tool()
    def export_agent_skill_md_bundle(base_url: str = "http://127.0.0.1:8100") -> str:
        """Export the dynamic SKILL.md bundle with all 51 MCP tools, active runtime context and four workflow contracts."""
        try:
            return _json(export_skill_bundle(base_url=base_url, store=active_store()))
        except ValueError as exc:
            return _json({"status": "error", "error": str(exc)})

    return {
        "run_entry_c_micro_cent_radar": run_entry_c_micro_cent_radar,
        "build_one_shoot_three_cuts_production_pack": build_one_shoot_three_cuts_production_pack,
        "mine_competitor_negative_reviews_to_counter_pack": mine_competitor_negative_reviews_to_counter_pack,
        "export_agent_skill_md_bundle": export_agent_skill_md_bundle,
    }
