"""EMG-MCP v6.0.0-beta1 tools for Competitor Creative Velocity (2.1.1) and Dual-Source Product Launch Radar (2.1.2)."""
from __future__ import annotations

import json
import sys
from typing import Any

from mcp.types import ToolAnnotations

from ad_growth.creative_velocity import (
    _analyze_persisted_rows,
    analyze_creative_velocity,
    compute_creative_fingerprint,
    normalize_cadence,
    normalize_landing_page_url,
    resolve_velocity_category,
)
from ad_growth.product_launch_radar import (
    build_intercept_keyword_pack,
    dispatch_launch_feishu_brief,
    list_product_launches,
    scan_competitor_launches,
)
from ad_growth.workspace_slots import current_slot


def _dump(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)


def register_velocity_launch_mcp_tools(mcp: Any, store: Any) -> dict[str, Any]:
    """Register 2 v6.0.0-beta1 Creative Velocity & Launch Radar tools (bringing total catalog 64 -> 66)."""

    def active_store() -> Any:
        app_module = sys.modules.get("app")
        return getattr(app_module, "store", store) if app_module is not None else store

    @mcp.tool(
        annotations=ToolAnnotations(
            title="分析竞对广告上线量双口径差集与变体集中度",
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        )
    )
    async def analyze_competitor_creative_velocity(
        category_id: str = "baby_monitor_bm04",
        cadence: str = "weekly",
        snapshots_json: str = "",
    ) -> str:
        """读取或无副作用测算竞对近 8 周双口径上新趋势（Ad ID 实例差集 vs 去重真新片指纹差集）、归一化 LP 7 日变体集中度与三大异动预警。"""
        try:
            cid, cad = resolve_velocity_category(category_id), normalize_cadence(cadence)
            if str(snapshots_json or "").strip():
                raw_rows = json.loads(snapshots_json)
                if not isinstance(raw_rows, list) or not raw_rows:
                    return _dump({"status": "error", "message": "snapshots_json 必须为非空 JSON 数组"})
                slot = current_slot()
                inline_rows = []
                for i, r in enumerate(raw_rows):
                    brand = str(r.get("brand_name") or r.get("brand") or "Competitor").strip()
                    raw_lp = str(r.get("landing_page_url") or r.get("lp_url") or r.get("url") or "").strip()
                    fmt = str(r.get("format_type") or r.get("format") or "video").strip().lower()
                    inline_rows.append({
                        "snapshot_row_id": f"inline:{i}", "workspace_slot": slot, "category_id": cid, "cadence": cad,
                        "period_key": str(r.get("period_key") or r.get("period") or "W51").strip(),
                        "brand_name": brand, "is_own_brand": "momcozy" in brand.lower(),
                        "camp": str(r.get("camp") or ("own" if "momcozy" in brand.lower() else "direct")),
                        "ad_id": str(r.get("ad_id") or f"AD-{i + 1}").strip(),
                        "creative_fingerprint": compute_creative_fingerprint({**r, "brand_name": brand, "landing_page_url": raw_lp}),
                        "format_type": fmt if fmt in {"video", "image", "carousel"} else "video",
                        "active_days": int(r.get("active_days") or 7), "raw_landing_url": raw_lp,
                        "normalized_lp": normalize_landing_page_url(raw_lp), "headline": str(r.get("headline") or ""), "uploaded_at": "",
                    })
                return _dump(_analyze_persisted_rows(inline_rows, slot=slot, cid=cid, cad=cad))
            return _dump(analyze_creative_velocity(active_store(), category_id=cid, cadence=cad))
        except Exception as exc:
            return _dump({"status": "error", "error_type": type(exc).__name__, "message": str(exc)})

    @mcp.tool(
        annotations=ToolAnnotations(
            title="扫描竞对独立站与新落地页双源新品雷达",
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=True,
        )
    )
    async def scan_competitor_product_launches(
        action: str = "summary",
        category_id: str = "baby_monitor_bm04",
        launch_id: str = "",
        targets_json: str = "",
        use_exa: bool = False,
        max_cost_usd: float = 0.0,
    ) -> str:
        """执行竞对独立站 (/products.json + /sitemap.xml) 与新落地页双源新品雷达探测、选品群卡片预览或运营截流词包生成（受 $220/$15 预算锁与 mcp_jobs 45s 异步保护）。"""
        act = str(action or "summary").strip().lower()
        s = active_store()
        try:
            if act == "summary":
                return _dump(list_product_launches(s, category_id=category_id))
            if act == "scan":
                targets = json.loads(targets_json) if str(targets_json or "").strip() else None
                if targets is not None and not isinstance(targets, list):
                    return _dump({"status": "error", "message": "targets_json 必须为 JSON 数组"})
                return _dump(await scan_competitor_launches(s, category_id=category_id, targets=targets, use_exa=bool(use_exa), max_cost_usd=float(max_cost_usd or 0.0)))
            if act == "intercept_keywords":
                return _dump(build_intercept_keyword_pack(s, category_id=category_id, launch_id=launch_id))
            if act == "feishu_preview":
                return _dump(await dispatch_launch_feishu_brief(s, category_id=category_id, launch_id=launch_id, dry_run=True))
            return _dump({"status": "error", "message": f"不支持的 action: {action}"})
        except Exception as exc:
            return _dump({"status": "error", "error_type": type(exc).__name__, "message": str(exc)})

    return {
        "analyze_competitor_creative_velocity": analyze_competitor_creative_velocity,
        "scan_competitor_product_launches": scan_competitor_product_launches,
    }
