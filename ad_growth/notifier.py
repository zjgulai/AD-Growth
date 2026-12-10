"""
Feishu (Lark) & DingTalk Growth Ops Alerting Engine
- Pushes high-signal ROAS Leak Tickets (Momcozy P0 mismatches), Competitor Evergreen Threats (>=45d),
  and Top White-Space Creative Opportunities.
- Implements exact Feishu (second-level HMAC) and DingTalk (millisecond URL-encoded HMAC) signatures.
"""
import base64
import hashlib
import hmac
import time
import urllib.parse
from typing import Any
import httpx
from ad_growth.config import settings
from ad_growth.storage import AdGrowthStore


def compute_feishu_sign(timestamp_sec: int, secret: str) -> str:
    string_to_sign = f"{timestamp_sec}\n{secret}"
    hmac_code = hmac.new(string_to_sign.encode("utf-8"), digestmod=hashlib.sha256).digest()
    return base64.b64encode(hmac_code).decode("utf-8")


def compute_dingtalk_sign(timestamp_ms: int, secret: str) -> str:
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

    def build_cards(self) -> dict[str, Any]:
        tel = self.store.get_telemetry()
        mismatches = self.store.get_mismatches()
        momcozy_leaks = [m for m in mismatches if m["brand"].lower() == "momcozy"]
        comp_risks = [m for m in mismatches if m["brand"].lower() != "momcozy"][:3]
        comp_winners = [
            a for a in self.store.list_ads(winners_only=True) if a["brand"].lower() != "momcozy"
        ][:3]
        whitespace = self.store.discover_whitespace()[:2]

        leak_lines = [
            f"• **[{m['ad_id']} · 在投{m['days_active']}天]** `{m['message_match']}`\n  标题: {m['headline']}\n  **整改工单**: {m['action_recommendation']}"
            for m in momcozy_leaks
        ] or ["• ✅ 当前本品在投广告落地页首屏 100% 闭环！"]

        winner_lines = [
            f"• **{w['brand']} [{w['ad_id']} · {w['days_active']}d · W={w['signal_weight']}]** 痛点 `{w['pain_point_cluster']}`\n  钩子: {w['headline']} → **反制产线**: `{w['momcozy_counter_line']}`"
            for w in comp_winners
        ] or ["• 暂无超过 45 天的竞品常青素材"]

        ws_lines = [
            f"• **{ws['pain_point_cluster']} × {ws['maternal_persona']}** (机会分 `{ws['opportunity_score']}` | 本品占比 `{ws['momcozy_share_pct']}%`)\n  建议动作: {ws['strategic_angle']}"
            for ws in whitespace
        ]

        comp_leak_lines = [
            f"• **{c['brand']} [{c['ad_id']}]** `{c['message_match'] if c['message_match'] != 'MATCHES' else c['claim_risk']}`: {c['headline']}"
            for c in comp_risks
        ]

        md_body = (
            f"**⚡ 引擎遥测**: 分析 `{tel.get('unique_analyzed_ads', 0)}` 条母婴素材 | "
            f"`{tel.get('typed_judgements', 0)}` 次强类型判定 | 吞吐 `{tel.get('judgements_per_sec', 0)}/s` | "
            f"成本 `${tel.get('total_cost_usd', 0):.4f}`\n\n"
            f"---\n### 🚨 一、Momcozy 本品当周 P0 落地页止损单 ({len(momcozy_leaks)} 条)\n"
            + "\n".join(leak_lines)
            + "\n\n---\n### 🔥 二、四大竞品常青印钞机雷达 (存活 ≥ 45天)\n"
            + "\n".join(winner_lines)
            + "\n\n---\n### 🎯 三、下周编导高潜空白拍片切口 Top 2\n"
            + "\n".join(ws_lines)
            + ("\n\n---\n### ⚠️ 四、竞品落地页漏损与 FDA 违规情报\n" + "\n".join(comp_leak_lines) if comp_leak_lines else "")
        )

        header_color = "red" if momcozy_leaks else "wathet"
        title_text = (
            f"🚨 Momcozy 增长作战警报：检出 {len(momcozy_leaks)} 条本品落地页漏损 & {len(comp_winners)} 条竞品常青爆款"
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
                "momcozy_p0_leaks": len(momcozy_leaks),
                "competitor_evergreen_tracked": len(comp_winners),
                "top_whitespace_clusters": [w["pain_point_cluster"] for w in whitespace],
            },
            "feishu_card": feishu_card,
            "dingtalk_card": dingtalk_card,
        }

    async def push_alert(self, dry_run: bool = False) -> dict[str, Any]:
        bundle = self.build_cards()
        has_feishu = bool(settings.feishu_webhook_url)
        has_ding = bool(settings.dingtalk_webhook_url)

        if dry_run or (not has_feishu and not has_ding):
            return {
                "status": "preview_only",
                "dry_run": True,
                "channels_sent": [],
                "hint": "Configure FEISHU_WEBHOOK_URL or DINGTALK_WEBHOOK_URL in .env for live push.",
                **bundle,
            }

        sent: list[dict[str, Any]] = []
        async with httpx.AsyncClient(timeout=10.0) as client:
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
