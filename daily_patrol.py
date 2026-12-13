#!/usr/bin/env python3
"""
Momcozy AD-Growth automated daily patrol runner (Cron & GitHub Actions ready).

Five-stage unattended pipeline:
  1. Sync runtime config and optionally apply a temporary scenario preset.
  2. Run right-brain competitor ingestion, multimodal enrichment, and 16-dimension classification.
  3. Import Meta performance CSV and reconcile Shopify/Amazon orders into the L0 G2 gate.
  4. Export the standalone executive HTML snapshot and machine-readable patrol JSON summary.
  5. Push or preview the signed dual-brain Feishu/DingTalk alert card.

Exit codes:
  0 -> Patrol completed normally.
  1 -> Fatal execution, validation, or configuration error.
  2 -> Patrol completed and L0 P0-HALT is active while --fail-on-p0-halt is enabled.
"""
import argparse
import asyncio
from dataclasses import asdict
import datetime as dt
import json
import os
from pathlib import Path
import sys
import time
from typing import Any

from ad_growth.classifier import HighThroughputAdClassifier
from ad_growth.config import settings
from ad_growth.decision_engine import generate_8gate_five_part_tickets
from ad_growth.ingestors import fetch_apify_brand_ads, load_seed_csv, parse_csv_content
from ad_growth.kb_bridge import propose_knowledge_card_to_staging
from ad_growth.meta_csv_parser import MAX_META_CSV_BYTES, parse_meta_ads_manager_csv
from ad_growth.multimodal import MultimodalEnricher
from ad_growth.notifier import GrowthAlertNotifier
from ad_growth.data_hub_store import get_policy as get_data_hub_policy, purge_expired_raw_cache
from ad_growth.live_radar import run_entry_c_two_stage_radar
from ad_growth.order_reconciler import (
    MAX_ORDER_CSV_BYTES,
    build_live_l0_health,
    parse_third_party_orders_csv,
    reconcile_meta_vs_real_orders,
)
from ad_growth.report_exporter import export_weekly_snapshot_to_file
from ad_growth.runtime_config import runtime_config
from ad_growth.storage import AdGrowthStore
from ad_growth.trigger_hub import synthesize_cross_domain_trigger_hub
from ad_growth.schema import AdRawRecord

MAX_COMPETITOR_CSV_BYTES = 10 * 1024 * 1024


class PatrolArgumentParser(argparse.ArgumentParser):
    """Keep exit code 2 reserved for the L0 P0-HALT monitoring contract."""

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(1, f"error: {message}\n")


def _resolve_csv_path(raw_path: str, label: str, max_bytes: int) -> Path:
    if not raw_path.strip():
        raise ValueError(f"{label} 路径不能为空")
    target = Path(raw_path).expanduser().resolve()
    if not target.exists() or not target.is_file():
        raise ValueError(f"{label} 不存在: {target}")
    if target.suffix.lower() != ".csv":
        raise ValueError(f"{label} 仅支持 .csv 文件: {target.name}")
    size = target.stat().st_size
    if size > max_bytes:
        raise ValueError(f"{label} 超过 10MB 安全上限 ({size} bytes): {target.name}")
    return target


def _append_github_step_summary(summary_file: Path, data: dict[str, Any]) -> None:
    acc = data["account_summary"]
    l0 = data["l0_gate"]
    tel = data["right_brain_telemetry"]
    lines = [
        "## 🛰️ Momcozy AD-Growth 每日巡检战报",
        "",
        f"- **巡检状态**: `{data['status']}` (耗时 `{data['elapsed_sec']}s`)",
        f"- **生效预设**: `{data['preset'].get('active_preset_name', '-')}`",
        f"- **L0 追踪健康闸**: `{l0['status']}` (Purchase EQ `{l0['metrics']['purchase_eq']}` · G2 差异 `{l0['metrics']['order_discrepancy_pct']}%`)",
        f"- **双口径 KPI**: CEO 全域 Halo MER **`{acc['ceo_halo_mer']}x`** | 全口径 CAC **`¥{acc['ceo_full_cac_rmb']}`** | 平台直接 ROAS **`{acc['exec_aggregate_roas']}x`**",
        f"- **工单与情报**: G0–G8 P0 工单 **`{data['p0_tickets_count']}` 条** | 拆解竞品素材 **`{tel['unique_analyzed_ads']}` 条** (`{tel['typed_judgements']}` 次判定 · `${tel['total_cost_usd']:.4f}`)",
        f"- **战报快照**: `{Path(data['report_export']['file_path']).name}` ({data['report_export']['file_size_kb']} KB)",
        f"- **飞书/钉钉推送**: `{data['notification']['status']}`",
        "",
    ]
    with summary_file.open("a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


async def run_daily_patrol(
    *,
    source: str = "seed_csv",
    source_target: str = "",
    meta_csv_path: str = "",
    orders_csv_path: str = "",
    orders_platform: str = "auto",
    orders_scope: str = "auto",
    preset_id: str = "",
    daily_budget_usd: float = 1500.0,
    focus_sku: str = "M5",
    focus_channel: str = "tiktok_shop",
    report_dir: str = "data/reports",
    report_path: str = "",
    dry_run: bool = False,
    skip_notify: bool = False,
    stage_card_for: str = "",
    json_summary_out: str = "",
    store: AdGrowthStore | None = None,
) -> dict[str, Any]:
    if daily_budget_usd <= 0:
        raise ValueError("daily_budget_usd 必须大于 0")
    if source not in {"seed_csv", "csv_file", "apify_live", "entry_c_radar"}:
        raise ValueError(f"未知竞品素材输入源: {source}")

    if report_path and Path(report_path).suffix.lower() not in {".html", ".htm"}:
        raise ValueError("report_path 必须以 .html 或 .htm 结尾")
    if focus_sku.upper() not in runtime_config.get_skus():
        raise ValueError(f"未知 focus_sku: {focus_sku}")

    # Preflight every file input before mutating either brain or spending classifier tokens.
    source_csv_file = (
        _resolve_csv_path(source_target, "竞品素材 CSV", MAX_COMPETITOR_CSV_BYTES)
        if source == "csv_file"
        else None
    )
    meta_file = _resolve_csv_path(meta_csv_path, "Meta 表现 CSV", MAX_META_CSV_BYTES) if meta_csv_path else None
    orders_file = _resolve_csv_path(orders_csv_path, "三方订单 CSV", MAX_ORDER_CSV_BYTES) if orders_csv_path else None

    t0 = time.perf_counter()
    started_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    active_store = store or AdGrowthStore()
    classifier = HighThroughputAdClassifier()
    enricher = MultimodalEnricher()
    notifier = GrowthAlertNotifier(active_store)

    print(f"🛰️ [AD-Growth Daily Patrol] Started at {started_at}")

    config_snapshot = runtime_config.snapshot_state() if preset_id else None
    try:
        # Stage 1: Sync runtime config and optional temporary preset.
        preset_event: dict[str, Any] = {
            "applied": False,
            "temporary": bool(preset_id),
            "active_preset_id": runtime_config.get_active_preset_id(),
        }
        if preset_id:
            applied = runtime_config.apply_preset(preset_id=preset_id, dry_run=False)
            preset_event = {
                "applied": True,
                "temporary": True,
                "active_preset_id": applied["preset_id"],
                "active_preset_name": applied["preset_name"],
                "changes_count": len(applied["changes_applied"]),
            }
            print(f"  [1/5] 🎛️ Temporarily applied preset '{applied['preset_name']}' ({len(applied['changes_applied'])} params updated)")
        else:
            full_cfg = runtime_config.get_full_payload()
            preset_event["active_preset_name"] = full_cfg["active_preset_name"]
            print(f"  [1/5] 🎛️ Using active preset: {full_cfg['active_preset_name']} ({full_cfg['active_preset_id']})")

        # Stage 2: Right-brain batch ingestion and 16-dimension classification.
        if source == "csv_file":
            assert source_csv_file is not None
            records = parse_csv_content(source_csv_file.read_text(encoding="utf-8-sig", errors="replace"))
        elif source == "apify_live":
            brands = [b.strip() for b in (source_target or "Momcozy,Eufy,Elvie,Medela,Spectra").split(",") if b.strip()]
            if not brands:
                raise ValueError("apify_live 至少需要一个品牌名")
            records = await fetch_apify_brand_ads(brands, settings.apify_api_token)
        elif source == "entry_c_radar":
            radar_result = await run_entry_c_two_stage_radar(
                active_store,
                competitor_domain_or_brand=source_target or "eufy.com",
                provider="auto",
                max_ads=120,
                persist_winners=True,
            )
            records = [
                AdRawRecord(
                    ad_id=str(ad.get("ad_id") or "unknown"),
                    brand=str(ad.get("brand") or "unknown"),
                    days_active=int(ad.get("days_active") or 0),
                    variant_count=int(ad.get("variant_count") or 1),
                    media_type=str(ad.get("media_type") or "video"),
                    media_url=str(ad.get("media_url") or ""),
                    headline=str(ad.get("headline") or ""),
                    body_copy=str(ad.get("body_copy") or ""),
                    cta_text=str(ad.get("cta_text") or "Shop Now"),
                    visual_notes=str(ad.get("visual_notes") or ""),
                    landing_page_url=str(ad.get("landing_page_url") or ""),
                    lp_hero_text=str(ad.get("lp_hero_text") or ""),
                )
                for ad in radar_result.get("winners", [])
            ]
            print(
                f"  [2/5] 🛰️ Entry-C scanned {radar_result.get('scanned_ads', 0)} ads; "
                f"deep-dived {len(radar_result.get('winners', []))} evergreen winners "
                f"(waste saved {radar_result.get('cost_receipt', {}).get('multimodal_waste_saved_pct', 0)}%)"
            )
        else:
            records = load_seed_csv()
        if not records:
            raise ValueError("竞品素材输入源没有返回任何有效广告行；已阻止清空右脑数据库")

        enriched = await enricher.enrich_batch(records)
        rows, telemetry = await classifier.classify_batch(enriched)
        if not rows:
            raise ValueError("16 维拆解没有产出任何有效广告行；已阻止清空右脑数据库")
        active_store.save_batch(rows, telemetry, replace=True)
        print(
            f"  [2/5] ⚡ Classified {telemetry.unique_analyzed_ads} unique ads "
            f"({telemetry.typed_judgements} judgements @ {telemetry.judgements_per_sec}/s, ${telemetry.total_cost_usd:.4f})"
        )

        # Stage 3: Left-brain Meta CSV import, L0 G2 reconciliation, and G0-G8 audit.
        meta_import_report: dict[str, Any] | None = None
        if meta_file is not None:
            m_file = meta_file
            perf_rows, m_rep = parse_meta_ads_manager_csv(
                raw_bytes_or_text=m_file.read_bytes(),
                filename=m_file.name,
                existing_message_match_map=active_store.lookup_message_match_map(),
                historical_peak_ctr_map=active_store.lookup_historical_peak_ctr_map(),
            )
            if not perf_rows:
                raise ValueError(f"Meta 表现 CSV 没有有效在投广告行: {m_file.name}")
            meta_import_report = {"mode": "uploaded_meta_csv", **asdict(m_rep)}
            active_store.save_meta_performance_ads(perf_rows, meta_import_report)
            print(
                f"  [3/5] 📊 Imported Meta CSV '{m_file.name}' -> {m_rep.unique_ads_loaded} ads "
                f"({m_rep.detected_currency}, skipped {m_rep.summary_or_empty_rows_skipped} summary rows)"
            )

        persisted_ads, audit_meta = active_store.load_meta_performance_ads()
        if orders_file is not None:
            o_file = orders_file
            erp_snap = parse_third_party_orders_csv(
                raw_bytes_or_text=o_file.read_bytes(),
                filename=o_file.name,
                platform=orders_platform,
                attribution_scope=orders_scope,
            )
            reconciled = reconcile_meta_vs_real_orders(erp_snap, persisted_ads)
            active_store.save_l0_reconciliation(reconciled)
            print(
                f"  [3/5] 🧾 Reconciled {reconciled['platform'].upper()} orders '{o_file.name}': "
                f"Meta {reconciled['meta_orders_count']} vs Real {reconciled['real_orders_count']} "
                f"(Discrepancy {reconciled['order_discrepancy_pct']}% -> {reconciled['g2_status']})"
            )

        l0_health, live_rec = build_live_l0_health(active_store)
        if live_rec is not None:
            active_store.save_l0_reconciliation(live_rec)

        diagnosis = generate_8gate_five_part_tickets(
            ads=persisted_ads,
            l0_health=l0_health,
            daily_budget_usd=daily_budget_usd,
            data_source_meta=audit_meta,
        )
        l0_gate = diagnosis["l0_gate"]
        p0_tickets = [t for t in diagnosis["tickets"] if "P0" in t["priority"]]
        try:
            trigger_hub = synthesize_cross_domain_trigger_hub(active_store)
        except Exception as exc:
            trigger_hub = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
        trigger_hub_overview = {
            "status": trigger_hub.get("status", "error"),
            "engine_count": trigger_hub.get("engine_count", 0),
            "raw_signal_count": trigger_hub.get("raw_signal_count", 0),
            "deduplicated_count": trigger_hub.get("deduplicated_count", 0),
            "strategic_conflict_count": trigger_hub.get("strategic_conflict_count", 0),
            "tier_counts": trigger_hub.get("tier_counts", {}),
            "top_incidents": [x.get("title", "") for x in trigger_hub.get("incidents", [])[:5]],
            "error": trigger_hub.get("error", ""),
        }
        print(
            f"  [3/5] 🛡️ L0 Gate: {l0_gate['status']} | Account Exec ROAS: {diagnosis['account_summary']['exec_aggregate_roas']}x | "
            f"CEO Halo MER: {diagnosis['account_summary']['ceo_halo_mer']}x | P0 Tickets: {len(p0_tickets)}"
        )

        # Stage 4: Export standalone executive HTML snapshot.
        if report_path:
            target_report = Path(report_path).expanduser().resolve()
        else:
            stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            target_report = (Path(report_dir) / f"Momcozy_Daily_Patrol_{stamp}.html").resolve()

        export_res = export_weekly_snapshot_to_file(
            store=active_store,
            output_path=str(target_report),
            daily_budget_usd=daily_budget_usd,
            focus_sku=focus_sku,
            focus_channel=focus_channel,
        )
        print(f"  [4/5] 📄 Exported Executive Snapshot -> {export_res['file_path']} ({export_res['file_size_kb']} KB)")

        # Stage 5: Notify and optionally stage one AD-Agent knowledge card.
        if skip_notify:
            notify_res: dict[str, Any] = {"status": "skipped_by_flag", "dry_run": dry_run, "channels_sent": []}
            print("  [5/5] 🔕 Webhook notification skipped (--skip-notify)")
        else:
            notify_res = await notifier.push_alert(
                dry_run=dry_run,
                daily_budget_usd=daily_budget_usd,
                report_path=export_res["file_path"],
                extra_note=f"定时巡检完成于 {dt.datetime.now().strftime('%Y-%m-%d %H:%M')} · 数据源 {source}",
            )
            print(
                f"  [5/5] 📨 Alert status: {notify_res['status']} | "
                f"Channels sent: {len(notify_res.get('channels_sent', []))} | "
                f"L0 P0-HALT: {notify_res['summary']['l0_p0_halt']}"
            )

        staging_res: dict[str, Any] | None = None
        if stage_card_for:
            staging_res = propose_knowledge_card_to_staging(
                store=active_store,
                competitor=stage_card_for,
                dry_run=dry_run,
            )
            print(f"  [5/5] 📚 AD-Agent staging proposal ({stage_card_for}): {staging_res['status']}")

        try:
            cache_policy = get_data_hub_policy(active_store)
            expired_md_cache_purged = purge_expired_raw_cache(active_store, ttl_days=int(cache_policy.get("cache_ttl_days") or 7))
        except Exception as exc:
            expired_md_cache_purged = 0
            print(f"  [cache] ⚠️ Markdown cache purge skipped: {type(exc).__name__}: {exc}")

        elapsed_sec = round(time.perf_counter() - t0, 2)
        summary: dict[str, Any] = {
            "status": "p0_halt_alert" if l0_gate["p0_halt"] else "ok",
            "started_at": started_at,
            "elapsed_sec": elapsed_sec,
            "preset": preset_event,
            "right_brain_telemetry": asdict(telemetry),
            "meta_import_report": meta_import_report,
            "l0_gate": l0_gate,
            "l0_reconciliation": live_rec,
            "account_summary": diagnosis["account_summary"],
            "p0_tickets_count": len(p0_tickets),
            "total_tickets_count": len(diagnosis["tickets"]),
            "trigger_hub_overview": trigger_hub_overview,
            "expired_md_cache_purged": expired_md_cache_purged,
            "report_export": export_res,
            "notification": {
                "status": notify_res.get("status"),
                "dry_run": notify_res.get("dry_run"),
                "channels_sent": notify_res.get("channels_sent", []),
                "summary": notify_res.get("summary", {}),
            },
            "ad_agent_staging": (
                {
                    "status": staging_res.get("status"),
                    "kb_audit_passed": staging_res.get("kb_audit_passed"),
                    "staging_markdown_path": staging_res.get("staging_markdown_path"),
                }
                if staging_res
                else None
            ),
        }

        if json_summary_out:
            out_p = Path(json_summary_out).expanduser().resolve()
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

        gh_summary_file = os.getenv("GITHUB_STEP_SUMMARY", "").strip()
        if gh_summary_file:
            _append_github_step_summary(Path(gh_summary_file), summary)

        print(f"✅ [AD-Growth Daily Patrol] Finished in {elapsed_sec}s (status={summary['status']})")
        return summary
    finally:
        if config_snapshot is not None:
            runtime_config.restore_snapshot(config_snapshot)


def _build_arg_parser() -> argparse.ArgumentParser:
    p = PatrolArgumentParser(description="Momcozy AD-Growth automated daily patrol runner")
    p.add_argument("--source", default="seed_csv", choices=["seed_csv", "csv_file", "apify_live", "entry_c_radar"])
    p.add_argument("--source-target", default="", help="CSV path (csv_file), brand names (apify_live), or competitor domain/brand (entry_c_radar)")
    p.add_argument("--meta-csv", default="", help="Optional Meta Ads Manager exported CSV path")
    p.add_argument("--orders-csv", default="", help="Optional Shopify/Amazon real orders CSV path for L0 G2 gate")
    p.add_argument("--orders-platform", default="auto", choices=["auto", "shopify", "amazon", "erp_generic"])
    p.add_argument("--orders-scope", default="auto", choices=["auto", "all_paid", "meta_utm_only"])
    p.add_argument("--preset", default="", help="Temporarily apply a scenario preset for this patrol only")
    p.add_argument("--daily-budget", type=float, default=1500.0)
    p.add_argument("--focus-sku", default="M5")
    p.add_argument("--focus-channel", default="tiktok_shop", choices=["shopify_dtc", "tiktok_shop", "amazon_halo"])
    p.add_argument("--report-dir", default="data/reports")
    p.add_argument("--report-path", default="")
    p.add_argument("--dry-run", action="store_true", help="Preview Feishu/DingTalk cards without sending HTTP requests")
    p.add_argument("--skip-notify", action="store_true", help="Skip Feishu/DingTalk alerting completely")
    p.add_argument("--stage-card-for", default="", help="Optional competitor name to propose to AD-Agent staging/")
    p.add_argument("--json-summary-out", default="data/reports/latest_patrol_summary.json")
    p.add_argument(
        "--fail-on-p0-halt",
        action="store_true",
        help="Exit with code 2 when the L0 G2 P0-HALT circuit breaker is active",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    try:
        args = _build_arg_parser().parse_args(argv)
    except SystemExit as exc:
        return int(exc.code or 0)
    if args.daily_budget <= 0:
        print("❌ --daily-budget must be greater than 0", file=sys.stderr)
        return 1
    try:
        summary = asyncio.run(
            run_daily_patrol(
                source=args.source,
                source_target=args.source_target,
                meta_csv_path=args.meta_csv,
                orders_csv_path=args.orders_csv,
                orders_platform=args.orders_platform,
                orders_scope=args.orders_scope,
                preset_id=args.preset,
                daily_budget_usd=args.daily_budget,
                focus_sku=args.focus_sku,
                focus_channel=args.focus_channel,
                report_dir=args.report_dir,
                report_path=args.report_path,
                dry_run=args.dry_run,
                skip_notify=args.skip_notify,
                stage_card_for=args.stage_card_for,
                json_summary_out=args.json_summary_out,
            )
        )
    except Exception as exc:
        print(f"❌ [AD-Growth Daily Patrol] Fatal error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    if args.fail_on_p0_halt and summary["l0_gate"]["p0_halt"]:
        print("🚨 Exiting with code 2 because --fail-on-p0-halt is set and L0 P0-HALT is active.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
