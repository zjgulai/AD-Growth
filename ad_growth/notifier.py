"""
Feishu (Lark) & DingTalk Dual-Brain Growth Ops Alerting Engine.
- Elevates L0 G2 third-party order reconciliation and P0-HALT to the top red banner.
- Combines active scenario preset, C1-C23 dual-caliber KPI, G0-G8 P0 tickets,
  Momcozy landing-page leaks, competitor evergreen winners, and whitespace opportunities.
- Implements exact Feishu (second-level HMAC) and DingTalk (millisecond URL-encoded HMAC) signatures.
"""
import base64
import hashlib
import hmac
from pathlib import Path
import time
import urllib.parse
from typing import Any

import httpx

from ad_growth.config import settings
from ad_growth.decision_engine import generate_8gate_five_part_tickets
from ad_growth.order_reconciler import build_live_l0_health
from ad_growth.runtime_config import runtime_config
from ad_growth.storage import AdGrowthStore


def compute_feishu_sign(timestamp_sec: int, secret: str) -> str:
    """Feishu custom bot signature: key is f'{timestamp}\\n{secret}', message is empty."""
    string_to_sign = f"{timestamp_sec}\n{secret}"
    hmac_code = hmac.new(string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
    return base64.b64encode(hmac_code).decode("utf-8")


def compute_dingtalk_sign(timestamp_ms: int, secret: str) -> str:
    """DingTalk custom bot signature: key is secret, message is f'{timestamp_ms}\\n{secret}'."""
    string_to_sign = f"{timestamp_ms}\n{secret}"
    hmac_code = hmac.new(
        secret.encode("utf-8"),
        string_to_sign.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()
    return urllib.parse.quote_plus(base64.b64encode(hmac_code))


class GrowthAlertNotifier:
    def __init__(self, store: AdGrowthStore) -> None:
        self.store = store

    def build_cards(
        self,
        daily_budget_usd: float = 1500.0,
        report_path: str = "",
        extra_note: str = "",
    ) -> dict[str, Any]:
        cfg = runtime_config.get_full_payload()
        active_preset_name = cfg["active_preset_name"]
        evergreen_days = int(cfg["params"]["evergreen_winner_min_days"])

        tel = self.store.get_telemetry()
        mismatches = self.store.get_mismatches()
        momcozy_leaks = [m for m in mismatches if m["brand"].lower() == "momcozy"]
        comp_winners = [
            a
            for a in self.store.list_ads(winners_only=True, winner_min_days=evergreen_days)
            if a["brand"].lower() != "momcozy"
        ][:3]
        whitespace = self.store.discover_whitespace()[:2]

        l0_health, live_rec = build_live_l0_health(self.store)
        persisted_ads, audit_meta = self.store.load_meta_performance_ads()
        diag = generate_8gate_five_part_tickets(
            ads=persisted_ads,
            l0_health=l0_health,
            daily_budget_usd=daily_budget_usd,
            data_source_meta=audit_meta,
        )
        l0_gate = diag["l0_gate"]
        acc = diag["account_summary"]
        g0_g8_p0 = [t for t in diag["tickets"] if "P0" in t["priority"]]

        if l0_gate["p0_halt"]:
            rec_detail = (
                f" | {live_rec['platform'].upper()} 实测差异 {live_rec['order_discrepancy_pct']}% ({live_rec['direction']})"
                if live_rec
                else ""
            )
            trigger_text = " ; ".join(l0_gate["triggers"]) or "L0 tracking gate triggered"
            l0_block = (
                f"🚨 **【L0 追踪熔断 P0-HALT 激活】** 全局冻结调价/关停写操作{rec_detail}\n"
                f"• 触发原因: `{trigger_text}`\n"
                f"• 立即动作: 优先排查 CAPI `event_id` 去重与三方订单回传，未修复前严禁误杀素材！\n\n"
            )
        elif live_rec is not None:
            l0_block = (
                f"🧾 **L0 G2 真实对账**: `{live_rec['g2_status']}` ({live_rec['platform'].upper()} · "
                f"Meta {live_rec['meta_orders_count']}单 vs 真实 {live_rec['real_orders_count']}单 · "
                f"差异 `{live_rec['order_discrepancy_pct']}%`)\n"
            )
        else:
            l0_block = f"🧾 **L0 追踪闸门**: `{l0_gate['status']}` (Purchase EQ `{l0_gate['metrics']['purchase_eq']}`)\n"

        ticket_lines = [
            f"• **[{t['ad_id']} · {t['sku_code']}]** `{t['priority']}` ({t['automation_level']})\n"
            f"  动作: {t['five_part_contract']['4_smallest_action']}"
            for t in g0_g8_p0[:3]
        ] or ["• ✅ G0–G8 账户层当前无 P0 级止损/断层工单"]

        leak_lines = [
            f"• **[{m['ad_id']} · 在投{m['days_active']}天]** `{m['message_match']}`: {m['headline']}\n"
            f"  整改: {m['action_recommendation']}"
            for m in momcozy_leaks[:3]
        ] or ["• ✅ Momcozy 在投广告落地页首屏 100% 闭环"]

        winner_lines = [
            f"• **{w['brand']} [{w['ad_id']} · {w['days_active']}d · W={w['signal_weight']}]** `{w['pain_point_cluster']}`\n"
            f"  钩子: {w['headline']} → **迎战产线**: `{w['momcozy_counter_line']}`"
            for w in comp_winners
        ] or [f"• 暂无超过 {evergreen_days} 天的竞品常青素材"]

        ws_lines = [
            f"• **{ws['pain_point_cluster']} × {ws['maternal_persona']}** (机会分 `{ws['opportunity_score']}` | 本品占比 `{ws['momcozy_share_pct']}%`)\n"
            f"  建议: {ws['strategic_angle']}"
            for ws in whitespace
        ]

        report_footer = f"\n\n📄 **高管战报快照**: `{Path(report_path).name}`" if report_path else ""
        note_footer = f"\nℹ️ {extra_note}" if extra_note else ""

        md_body = (
            f"{l0_block}"
            f"**🎛️ 生效预设**: `{active_preset_name}` | **双口径 KPI**: CEO 全域 Halo MER `{acc['ceo_halo_mer']}x` · "
            f"全口径 CAC `¥{acc['ceo_full_cac_rmb']}` · 平台直接 ROAS `{acc['exec_aggregate_roas']}x`\n"
            f"**⚡ 右脑遥测**: `{tel.get('unique_analyzed_ads', 0)}` Ads | `{tel.get('typed_judgements', 0)}` 判定 | "
            f"`{tel.get('judgements_per_sec', 0)}/s` | `${tel.get('total_cost_usd', 0):.4f}`\n\n"
            f"---\n### 🛡️ 一、G0–G8 账户层 P0 止损与安全闸工单 ({len(g0_g8_p0)} 条)\n"
            + "\n".join(ticket_lines)
            + f"\n\n---\n### 🚨 二、Momcozy 落地页首屏断层红榜 ({len(momcozy_leaks)} 条)\n"
            + "\n".join(leak_lines)
            + f"\n\n---\n### 🔥 三、四大竞品常青爆款雷达 (存活 ≥ {evergreen_days}天)\n"
            + "\n".join(winner_lines)
            + "\n\n---\n### 🎯 四、下周编导高潜空白拍片切口 Top 2\n"
            + "\n".join(ws_lines)
            + report_footer
            + note_footer
        )

        is_critical = l0_gate["p0_halt"] or len(momcozy_leaks) > 0 or len(g0_g8_p0) > 0
        header_color = "red" if is_critical else "wathet"
        if l0_gate["p0_halt"]:
            title_text = "🚨【P0-HALT 熔断】Momcozy 每日巡检：L0 追踪/订单差异超标，已冻结全盘写操作！"
        else:
            title_text = (
                f"📊 Momcozy 每日巡检战报：{len(g0_g8_p0)} 条账户P0 · "
                f"{len(momcozy_leaks)} 条落地页漏损 · {len(comp_winners)} 条竞品常青爆款"
            )

        feishu_card: dict[str, Any] = {
            "msg_type": "interactive",
            "card": {
                "config": {"wide_screen_mode": True},
                "header": {
                    "template": header_color,
                    "title": {"tag": "plain_text", "content": title_text},
                },
                "elements": [{"tag": "markdown", "content": md_body}],
            },
        }

        dingtalk_card: dict[str, Any] = {
            "msgtype": "markdown",
            "markdown": {
                "title": title_text,
                "text": f"## {title_text}\n\n{md_body}",
            },
        }

        return {
            "summary": {
                "active_preset_name": active_preset_name,
                "l0_p0_halt": bool(l0_gate["p0_halt"]),
                "l0_status": l0_gate["status"],
                "g0_g8_p0_tickets": len(g0_g8_p0),
                "momcozy_p0_leaks": len(momcozy_leaks),
                "competitor_evergreen_tracked": len(comp_winners),
                "top_whitespace_clusters": [w["pain_point_cluster"] for w in whitespace],
            },
            "feishu_card": feishu_card,
            "dingtalk_card": dingtalk_card,
        }

    async def push_alert(
        self,
        dry_run: bool = False,
        daily_budget_usd: float = 1500.0,
        report_path: str = "",
        extra_note: str = "",
    ) -> dict[str, Any]:
        bundle = self.build_cards(
            daily_budget_usd=daily_budget_usd,
            report_path=report_path,
            extra_note=extra_note,
        )
        has_feishu = bool(settings.feishu_webhook_url)
        has_ding = bool(settings.dingtalk_webhook_url)

        if dry_run or (not has_feishu and not has_ding):
            return {
                "status": "preview_only",
                "dry_run": True,
                "channels_sent": [],
                "hint": "Configure FEISHU_WEBHOOK_URL or DINGTALK_WEBHOOK_URL in .env / GitHub Secrets for live push.",
                **bundle,
            }

        sent: list[dict[str, Any]] = []
        async with httpx.AsyncClient(timeout=12.0) as client:
            if has_feishu:
                payload = dict(bundle["feishu_card"])
                if settings.feishu_secret:
                    ts = int(time.time())
                    payload["timestamp"] = str(ts)
                    payload["sign"] = compute_feishu_sign(ts, settings.feishu_secret)
                resp = await client.post(settings.feishu_webhook_url, json=payload)
                sent.append({"channel": "feishu", "http_status": resp.status_code, "body": resp.text[:200]})

            if has_ding:
                target_url = settings.dingtalk_webhook_url
                if settings.dingtalk_secret:
                    ts_ms = int(time.time() * 1000)
                    sign = compute_dingtalk_sign(ts_ms, settings.dingtalk_secret)
                    sep = "&" if "?" in target_url else "?"
                    target_url = f"{target_url}{sep}timestamp={ts_ms}&sign={sign}"
                resp = await client.post(target_url, json=bundle["dingtalk_card"])
                sent.append({"channel": "dingtalk", "http_status": resp.status_code, "body": resp.text[:200]})

        return {
            "status": "dispatched",
            "dry_run": False,
            "channels_sent": sent,
            **bundle,
        }
