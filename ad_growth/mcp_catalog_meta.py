"""EMG-MCP v1.0 catalog: 68 tools, 6 job toolsets, resources, prompts and host manifest metadata."""
from __future__ import annotations

import json
import os
import shlex
from typing import Any

from ad_growth import __version__
from ad_growth.config import settings

PROTOCOL_VERSION = __version__
MCP_SERVER_NAME = "Momcozy-AD-Growth"
MCP_SERVER_VERSION = PROTOCOL_VERSION
MCP_PROTOCOL_VERSION = "2025-03-26"
CANONICAL_MCP_URL = f"{settings.app_public_origin}/mcp"
AD_AGENT_KB_MCP_URL = "https://ad.sagegogo.com/mcp/"
DOMAIN_SEPARATION_NOTE = f"{CANONICAL_MCP_URL} = 投放诊断/雷达/合规/数据路由引擎；{AD_AGENT_KB_MCP_URL} = AD-Agent 投放知识库检索，严禁混用。"
PRODUCT_SLUG = "ad_growth"
PRODUCT_DISPLAY_NAME = "AD-Growth 双脑增长与数据枢纽"

ROLE_ORDER = {"guest": 0, "operator": 1, "admin": 2}
TOOLSET_ORDER = ("core", "meta_ops", "creative_compliance", "omnichannel", "causal_defense", "data_hub_admin")
ALWAYS_VISIBLE_TOOLS = {"list_available_mcp_toolsets", "get_mcp_job_status", "cancel_mcp_job"}
HEAVY_ASYNC_TOOLS = {
    "run_category_blitz_teardown",
    "run_entry_c_micro_cent_radar",
    "execute_budget_guarded_data_collection",
    "ingest_free_youtube_reddit_voc_to_counter_pack",
    "ingest_and_analyze_ads",
    "enrich_video_or_image_ad",
    "export_weekly_executive_snapshot",
    "mine_competitor_negative_reviews_to_counter_pack",
    "scan_offsite_brand_bidding_violations",
    "analyze_competitor_affiliate_landscape",
    "exa_discover_competitor_affiliates_and_gaps",
    "monid_live_brand_bidding_serp_sweep",
    "tikhub_harvest_youtube_and_creator_signals",
    "triage_brand_bidding_cases_9markets",
    "scan_competitor_product_launches",
}

TOOLSETS: dict[str, dict[str, Any]] = {
    "core": {"title": "共享基线与异步任务", "description": "元发现、只读总览、配置查询、L0 对账状态、异步任务查询/取消。"},
    "meta_ops": {"title": "Meta 投手专席", "description": "Meta CSV、G0-G8、预算宪法、TCPL、T6、Pre-flight、Action-Log。"},
    "creative_compliance": {"title": "创意编导与合规专席", "description": "竞品拆解、多模态、LP、心智空白、内容工厂、P0 合规与一拍三剪。"},
    "omnichannel": {"title": "Amazon 与达人全渠道专席", "description": "Amazon PPC、达人 NetCVR、合规 Brief、SKU 健康与毛利库存闸。"},
    "causal_defense": {"title": "增长总监与因果仲裁专席", "description": "geo-DiD、Hill mROAS、T4/反欺诈、高管周报。"},
    "data_hub_admin": {"title": "数据路由与管理员治理", "description": "Entry-C、VoC、Data Hub、SKILL 导出、全局配置、通知与 AD-Agent 桥。"},
}


def _m(toolset: str, role: str, title: str, ro: bool, destructive: bool, idem: bool, openworld: bool) -> dict[str, Any]:
    return {"toolset": toolset, "required_role": role, "annotations": {"title": title, "readOnlyHint": ro, "destructiveHint": destructive, "idempotentHint": idem, "openWorldHint": openworld}}


TOOL_METADATA: dict[str, dict[str, Any]] = {
    "list_available_mcp_toolsets": _m("core", "guest", "列出可用 MCP 岗位分包", True, False, True, False),
    "get_mcp_job_status": _m("core", "guest", "查询/长轮询异步任务结果", True, False, True, False),
    "cancel_mcp_job": _m("core", "operator", "取消运行中的异步任务", False, False, True, False),
    "run_cross_domain_trigger_hub": _m("core", "guest", "跨域 Trigger Hub 战略冲突仲裁", True, False, True, False),
    "get_runtime_config": _m("core", "guest", "查询运行时参数与 SKU 口径", True, False, True, False),
    "list_config_presets": _m("core", "guest", "列出经营场景预设", True, False, True, False),
    "get_meta_batch_trends": _m("core", "guest", "读取 Meta 批次趋势", True, False, True, False),
    "check_ad_agent_bridge_status": _m("core", "guest", "检查 AD-Agent 桥接状态", True, False, True, True),
    "list_provider_credentials_readiness": _m("core", "guest", "读取供应商密钥零回显就绪矩阵", True, False, True, False),
    "reconcile_third_party_orders_csv": _m("core", "guest", "读取或导入三方订单对账", False, True, False, False),
    "import_meta_ads_manager_csv": _m("meta_ops", "operator", "导入 Meta Ads Manager CSV", False, True, False, False),
    "run_g0_g8_eight_gate_diagnosis": _m("meta_ops", "guest", "运行 G0-G8 八道闸诊断", True, False, True, False),
    "plan_tcpl_80_20_testing_slots": _m("meta_ops", "guest", "规划 TCPL 80/20 测试槽位", True, False, True, False),
    "compute_monthly_budget_constitution": _m("meta_ops", "guest", "计算月度预算宪法", True, False, True, False),
    "calibrate_tcpl_three_step_tool": _m("meta_ops", "guest", "执行 TCPL 三步校准", True, False, True, False),
    "run_t6_dual_track_monitor_tool": _m("meta_ops", "guest", "运行 T6 双轨消耗监控", True, False, True, False),
    "compile_meta_preflight_and_rules": _m("meta_ops", "guest", "编译 Meta 命名预检与自动规则", True, False, True, False),
    "audit_meta_object_names_tool": _m("meta_ops", "guest", "审计 Meta 对象命名", True, False, True, False),
    "record_executed_ticket_action": _m("meta_ops", "operator", "记录已执行工单动作", False, False, False, False),
    "list_action_logs_and_rollbacks": _m("meta_ops", "operator", "查询并复核 Action-Log 回滚账本", False, False, False, False),
    "run_category_blitz_teardown": _m("creative_compliance", "operator", "运行预算受控全品类实时采集或语料演练", False, False, False, True),
    "generate_category_whitespace_counter_play": _m("creative_compliance", "guest", "生成库存及合规受控的品类反击草案", True, False, True, False),
    "ingest_and_analyze_ads": _m("creative_compliance", "operator", "跑批拆解竞品素材", False, True, False, True),
    "enrich_video_or_image_ad": _m("creative_compliance", "operator", "多模态抽帧与素材理解", False, False, False, True),
    "audit_landing_page_mismatches": _m("creative_compliance", "guest", "审计落地页首屏断层", True, False, True, False),
    "compare_maternal_brands": _m("creative_compliance", "guest", "对比母婴品牌策略指纹", True, False, True, False),
    "discover_category_whitespace": _m("creative_compliance", "guest", "发现品类空白心智", True, False, True, False),
    "generate_na_eu_trust_content_pack": _m("creative_compliance", "guest", "生成 NA/EU 双轨内容包", True, False, True, False),
    "generate_amazon_listing_persuasion_chain": _m("creative_compliance", "guest", "生成 Amazon 说服链", True, False, True, False),
    "audit_creative_four_stage_veto_gate": _m("creative_compliance", "guest", "四道 P0 合规否决闸审计", True, False, True, False),
    "build_one_shoot_three_cuts_production_pack": _m("creative_compliance", "guest", "生成一拍三剪制作单", True, False, True, False),
    "analyze_amazon_search_terms_csv": _m("omnichannel", "operator", "分析 Amazon 搜索词报告", False, True, False, False),
    "analyze_competitor_affiliate_landscape": _m("omnichannel", "operator", "分析竞对联盟布局与异动", False, False, True, True),
    "exa_discover_competitor_affiliates_and_gaps": _m("omnichannel", "operator", "Exa 语义搜索竞对联盟与外链缺口", False, False, True, True),
    "monid_live_brand_bidding_serp_sweep": _m("causal_defense", "operator", "Monid 付费 SERP 品牌词竞价抓捕", False, False, True, True),
    "tikhub_harvest_youtube_and_creator_signals": _m("omnichannel", "operator", "TikHub YouTube 简介与达人指标核验", True, False, True, True),
    "plan_momcozy_affiliate_poaching_counter_offer": _m("omnichannel", "guest", "规划联盟挖角安全反报价", True, False, True, False),
    "evaluate_creator_affiliate_detox_csv": _m("omnichannel", "operator", "评估达人 NetCVR 排毒", False, True, False, False),
    "generate_compliant_influencer_brief": _m("omnichannel", "guest", "生成合规达人 Brief", True, False, True, False),
    "scan_sku_health_sabc_with_degradation": _m("omnichannel", "operator", "扫描 SKU S/A/B/C 健康度", False, True, False, False),
    "check_sku_profit_and_inventory_gate": _m("omnichannel", "guest", "检查 SKU 毛利库存硬闸", True, False, True, False),
    "scan_offsite_brand_bidding_violations": _m("causal_defense", "operator", "扫描站外品牌词违规竞价", False, False, True, True),
    "uncloak_and_attribute_suspicious_ad_url": _m("causal_defense", "guest", "解包并归因可疑广告跳转链", True, False, True, True),
    "evaluate_geo_did_incrementality_csv": _m("causal_defense", "operator", "评估 geo-DiD 真实增量", False, True, False, False),
    "optimize_hill_marginal_roas_allocation": _m("causal_defense", "guest", "优化 Hill 边际 ROAS 预算分配", True, False, True, False),
    "audit_t4_audience_freshness_and_click_fraud": _m("causal_defense", "operator", "审计 T4 新鲜度与点击欺诈", False, True, False, False),
    "export_weekly_executive_snapshot": _m("causal_defense", "operator", "导出高管周报快照", False, False, False, False),
    "run_entry_c_micro_cent_radar": _m("data_hub_admin", "operator", "运行 Entry-C 微美分竞品雷达", False, False, False, True),
    "mine_competitor_negative_reviews_to_counter_pack": _m("data_hub_admin", "operator", "挖掘竞品差评生成反击包", False, True, False, False),
    "ingest_free_youtube_reddit_voc_to_counter_pack": _m("data_hub_admin", "operator", "零成本采集 YouTube/Reddit VoC", False, False, False, True),
    "discover_and_inspect_data_connectors": _m("data_hub_admin", "guest", "发现并 $0 询价数据连接器", True, False, True, True),
    "execute_budget_guarded_data_collection": _m("data_hub_admin", "operator", "执行预算受控数据采集", False, False, False, True),
    "calculate_data_stack_unit_economics": _m("data_hub_admin", "guest", "计算数据栈单位经济性", True, False, True, False),
    "export_agent_skill_md_bundle": _m("data_hub_admin", "guest", "导出动态 SKILL.md  bundle", True, False, True, False),
    "update_runtime_config": _m("data_hub_admin", "admin", "更新全局运行时参数", False, True, True, False),
    "apply_config_preset": _m("data_hub_admin", "admin", "应用经营场景预设", False, True, True, False),
    "save_custom_preset": _m("data_hub_admin", "admin", "保存自定义经营预设", False, False, False, False),
    "delete_custom_preset": _m("data_hub_admin", "admin", "删除自定义经营预设", False, True, True, False),
    "push_feishu_dingtalk_alert": _m("data_hub_admin", "admin", "推送飞书/钉钉告警", False, True, False, True),
    "propose_winning_card_to_ad_agent_staging": _m("data_hub_admin", "admin", "投递 AD-Agent staging 知识卡", False, True, False, True),
    "list_category_strategic_profiles": _m("core", "guest", "读取多品类双阵营战略档案与官方付费主体白名单", True, False, True, False),
    "upsert_category_profile_and_payer_whitelist": _m("data_hub_admin", "operator", "维护多品类战略红线档案与官方付费主体白名单", False, True, True, False),
    "triage_brand_bidding_cases_9markets": _m("causal_defense", "operator", "九国七平台品牌词零点击初筛与工单抓捕", False, False, False, True),
    "manage_brand_violation_case_and_dossier": _m("causal_defense", "guest", "管理品牌词五态违规工单与英文拒付证据包", False, False, True, False),
    "analyze_competitor_creative_velocity": _m("creative_compliance", "guest", "分析竞对广告上线量双口径差集与变体集中度", True, False, True, False),
    "scan_competitor_product_launches": _m("creative_compliance", "operator", "扫描竞对独立站与新落地页双源新品雷达", False, False, True, True),
    "analyze_category_search_pool_and_dislocation": _m("creative_compliance", "guest", "分析品类搜索词池季节曲线与Google-Meta搜投错位矩阵", False, False, True, False),
    "export_category_12group_wordlist_and_strategy": _m("creative_compliance", "guest", "导出12组Google投放词单与分价位双路径策略及AD-Agent草案", False, False, True, False),
}

for _heavy_tool_name in HEAVY_ASYNC_TOOLS:
    TOOL_METADATA[_heavy_tool_name]["supports_async_handoff"] = True


RESOURCE_DEFINITIONS: dict[str, dict[str, str]] = {
    "adgrowth://config/active": {"name": "active_config", "title": "当前活跃配置与 SKU 矩阵", "description": "当前活跃预设、34 项阈值与 6 大 SKU 实时矩阵 JSON", "mimeType": "application/json"},
    "adgrowth://skus/trust-facts": {"name": "sku_trust_facts", "title": "SKU 合规事实底座", "description": "6 大 SKU 客观技术参数与 NA/EU 合规事实底座 JSON", "mimeType": "application/json"},
    "adgrowth://hub/triggers": {"name": "trigger_hub", "title": "跨域 Trigger Hub", "description": "去重事件队列与 STRATEGIC_CONFLICT 战略冲突卡 JSON", "mimeType": "application/json"},
    "adgrowth://action-logs/rollbacks": {"name": "rollback_action_logs", "title": "待回滚 Action-Log 摘要", "description": "ROLLBACK_REQUIRED 与近期 21 列留痕摘要 JSON", "mimeType": "application/json"},
    "adgrowth://catalog/connectors": {"name": "connector_catalog", "title": "数据连接器目录", "description": "7 大场景 × 24 数据源目录、配额余量与防烧钱策略 JSON", "mimeType": "application/json"},
    "adgrowth://standard/emg-mcp-v1": {"name": "emg_mcp_standard", "title": "EMG-MCP v1.0 自描述", "description": "协议能力、Toolsets、RBAC 与异步工单契约 JSON", "mimeType": "application/json"},
}

PROMPT_DEFINITIONS: dict[str, dict[str, Any]] = {
    "morning-patrol": {"title": "晨间巡检", "description": "L0、Trigger Hub、工单与人工复核晨间巡检 SOP", "arguments": [{"name": "market", "required": False}, {"name": "daily_budget_usd", "required": False}]},
    "competitor-raid": {"title": "竞品突袭", "description": "Entry-C 两级雷达、常青赢家深拆与一拍三剪反击 SOP", "arguments": [{"name": "competitor", "required": False}, {"name": "market", "required": False}]},
    "voc-counter": {"title": "VoC 反击", "description": "竞品差评脱敏、货盘硬闸改派与合规反击 SOP", "arguments": [{"name": "topic", "required": False}, {"name": "market", "required": False}]},
    "causal-arbitration": {"title": "因果仲裁", "description": "geo-DiD 真增量、归因泡沫与 Hill 边际预算仲裁 SOP", "arguments": [{"name": "market", "required": False}]},
}


def role_allows(actual_role: str, required_role: str) -> bool:
    return ROLE_ORDER.get(actual_role, -1) >= ROLE_ORDER.get(required_role, 99)


def parse_toolset_selection(raw: str | None) -> list[str]:
    values = [part.strip() for part in str(raw or "").split(",") if part.strip()]
    unknown = sorted(set(values) - set(TOOLSET_ORDER))
    if unknown:
        raise ValueError(f"unknown MCP toolsets: {','.join(unknown)}")
    return list(dict.fromkeys(values))


def selected_tool_names(raw_selection: str | None = None) -> list[str]:
    selected = parse_toolset_selection(raw_selection)
    if not selected:
        return list(TOOL_METADATA)
    names = {name for name, meta in TOOL_METADATA.items() if meta["toolset"] in selected}
    names.update(ALWAYS_VISIBLE_TOOLS)
    return [name for name in TOOL_METADATA if name in names]


def validate_catalog(registered_names: list[str]) -> list[str]:
    expected = set(TOOL_METADATA)
    actual = set(registered_names)
    return sorted((expected - actual) | (actual - expected))


def list_toolsets_payload() -> dict[str, Any]:
    groups = {ts: [name for name, meta in TOOL_METADATA.items() if meta["toolset"] == ts] for ts in TOOLSET_ORDER}
    return {
        "status": "ok",
        "protocol_version": PROTOCOL_VERSION,
        "canonical_mcp_url": CANONICAL_MCP_URL,
        "domain_separation": DOMAIN_SEPARATION_NOTE,
        "total_tool_count": len(TOOL_METADATA),
        "always_visible_tools": sorted(ALWAYS_VISIBLE_TOOLS),
        "toolsets": [
            {"id": ts, **TOOLSETS[ts], "tool_count": len(groups[ts]), "tools": groups[ts]}
            for ts in TOOLSET_ORDER
        ],
    }


def render_resource(uri: str, store: Any) -> str:
    from ad_growth.content_factory import SKU_TRUST_FACTS
    from ad_growth.data_router import discover_connectors
    from ad_growth.runtime_config import runtime_config
    from ad_growth.trigger_hub import synthesize_cross_domain_trigger_hub

    if uri == "adgrowth://config/active":
        payload = runtime_config.get_full_payload()
    elif uri == "adgrowth://skus/trust-facts":
        payload = {"sku_trust_facts": SKU_TRUST_FACTS, "zero_secret_echo": True}
    elif uri == "adgrowth://hub/triggers":
        payload = synthesize_cross_domain_trigger_hub(store)
    elif uri == "adgrowth://action-logs/rollbacks":
        rows = store.list_action_logs("all", 30)
        rollback_rows = store.list_action_logs("ROLLBACK_REQUIRED", 100)
        payload = {"rollback_required_count": len(rollback_rows), "rollback_required": rollback_rows, "recent_action_logs": rows}
    elif uri == "adgrowth://catalog/connectors":
        payload = discover_connectors(store, scenario="all", tier="all")
    elif uri == "adgrowth://standard/emg-mcp-v1":
        payload = {"standard": "EMG-MCP v1.0", "protocol_version": PROTOCOL_VERSION, "mcp_protocol_version": MCP_PROTOCOL_VERSION, "tool_count": len(TOOL_METADATA), "toolsets": list_toolsets_payload()["toolsets"], "async_handoff_tools": sorted(HEAVY_ASYNC_TOOLS), "canonical_mcp_url": CANONICAL_MCP_URL, "domain_separation": DOMAIN_SEPARATION_NOTE}
    else:
        raise KeyError(uri)
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)


def render_prompt_text(name: str, arguments: dict[str, Any] | None = None) -> str:
    args = arguments or {}
    if name == "morning-patrol":
        text = f"执行 {args.get('market', 'NA')} 市场晨间巡检：先读 L0 G2 与 Trigger Hub，再列 P0/P1 工单、ROLLBACK_REQUIRED 与需要人工复核的动作；日预算 ${args.get('daily_budget_usd', '1500')}。禁止自动写广告账户。"
    elif name == "competitor-raid":
        text = f"对 {args.get('competitor', 'Eufy')} 在 {args.get('market', 'NA')} 执行竞品突袭：Entry-C 元数据扫描、只对常青赢家深拆、聚合一拍三剪，并输出合规反击制作单。"
    elif name == "voc-counter":
        text = f"围绕 {args.get('topic', 'wearable pump leak')} 在 {args.get('market', 'NA')} 执行 VoC 反击：采集/读取竞品差评，脱敏 verbatim，按库存与毛利硬闸改派 SKU，最后过 G1-G4。"
    elif name == "causal-arbitration":
        text = f"对 {args.get('market', 'NA')} 执行因果仲裁：读取 geo-DiD iROAS、平台归因泡沫率、品牌词挤占与 Hill 边际 ROAS，输出冻结/加预算建议；未知结果先查询不盲重试。"
    else:
        raise KeyError(name)
    return text


def host_config_templates() -> dict[str, Any]:
    base_headers = {"Authorization": "Bearer ${AD_GROWTH_MCP_TOKEN}", "X-MCP-Toolsets": "core,meta_ops"}
    sage_headers = {**base_headers, "X-Sage-Actor": "${SAGE_ACTOR}", "X-Sage-Workspace": "${SAGE_WORKSPACE}"}
    sage_remote = {"url": CANONICAL_MCP_URL, "transport": "streamable-http", "headers": sage_headers}
    generic_remote = {"url": CANONICAL_MCP_URL, "transport": "streamable-http", "headers": base_headers}
    proxy_cmd = f"ad-growth-mcp-proxy --remote {shlex.quote(CANONICAL_MCP_URL)} --toolsets core,meta_ops"
    return {
        "sage": {"display_name": "Sage (Sanbao 桌面 AgenticOS)", "streamable_http": sage_remote, "credential_injection": "Authorization Bearer + X-MCP-Toolsets", "auto_create_knowledge_base": False},
        "lobsterai": {"display_name": "LobsterAI", "streamable_http": generic_remote, "stdio_proxy_command": proxy_cmd},
        "cursor": {"display_name": "Cursor", "mcp_json": {"mcpServers": {"ad-growth": {"url": CANONICAL_MCP_URL, "headers": base_headers}}}, "stdio_proxy_command": proxy_cmd},
        "claude_code": {"display_name": "Claude Code", "mcp_json": {"mcpServers": {"ad-growth": {"type": "stdio", "command": "ad-growth-mcp-proxy", "args": ["--remote", CANONICAL_MCP_URL, "--toolsets", "core,meta_ops"], "env": {"AD_GROWTH_MCP_TOKEN": "${AD_GROWTH_MCP_TOKEN}"}}}}, "streamable_http": generic_remote},
    }


def build_public_manifest() -> dict[str, Any]:
    return {
        "product_slug": PRODUCT_SLUG,
        "display_name": PRODUCT_DISPLAY_NAME,
        "version": PROTOCOL_VERSION,
        "mcp_protocol_version": MCP_PROTOCOL_VERSION,
        "app_public_origin": settings.app_public_origin,
        "origin_explicitly_configured": bool(os.getenv("APP_PUBLIC_ORIGIN", "").strip()) or settings.app_public_origin != "https://aigc.sagegogo.com",
        "canonical_mcp_url": CANONICAL_MCP_URL,
        "well_known_url": f"{settings.app_public_origin}/.well-known/mcp.json",
        "domain_separation": DOMAIN_SEPARATION_NOTE,
        "tool_count": len(TOOL_METADATA),
        "heavy_tool_count": len(HEAVY_ASYNC_TOOLS),
        "resource_count": len(RESOURCE_DEFINITIONS),
        "prompt_count": len(PROMPT_DEFINITIONS),
        "toolsets": list_toolsets_payload()["toolsets"],
        "async_job_tools": {"status": "get_mcp_job_status", "cancel": "cancel_mcp_job", "heavy_tools": sorted(HEAVY_ASYNC_TOOLS), "wait_budget_default_sec": 45.0, "max_running_jobs": 4},
        "authentication": {"schemes": ["Authorization: Bearer <MCP_*_TOKEN>", "X-MCP-Token", "ad_growth_session cookie"], "query_token_allowed": False, "roles": ["guest", "operator", "admin"]},
        "context_headers": ["X-Sage-Actor", "X-Sage-Workspace", "X-ADG-Category"],
        "transports": {"streamable_http": CANONICAL_MCP_URL, "stdio_proxy": f"ad-growth-mcp-proxy --remote {shlex.quote(CANONICAL_MCP_URL)}", "local_stdio": "ad-growth-mcp"},
        "hosts": host_config_templates(),
        "zero_secret_echo": True,
    }


def apply_registered_tool_metadata(mcp: Any) -> list[str]:
    """Attach catalog RBAC annotations to every registered FastMCP tool; return missing names."""
    from mcp.types import ToolAnnotations

    missing = []
    tools = getattr(getattr(mcp, "_tool_manager", None), "_tools", {})
    for name, meta in TOOL_METADATA.items():
        tool = tools.get(name)
        if tool is None:
            missing.append(name)
            continue
        tool.annotations = ToolAnnotations(**meta["annotations"])
        tool.meta = {**(getattr(tool, "meta", None) or {}), "toolset": meta["toolset"], "requiredRole": meta["required_role"], "supportsAsyncHandoff": bool(meta.get("supports_async_handoff"))}
        if not getattr(tool, "title", None):
            tool.title = str(meta["annotations"]["title"])
    return missing
