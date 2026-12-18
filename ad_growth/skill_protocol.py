"""Dynamic SKILL.md / Agent collaboration protocol for the v4.9 Live Autopilot EMG-MCP OS."""
from __future__ import annotations

import os
import shlex
import sys
from datetime import datetime, timezone
from typing import Any

from ad_growth.config import settings
from ad_growth.mcp_catalog_meta import AD_AGENT_KB_MCP_URL, CANONICAL_MCP_URL, DOMAIN_SEPARATION_NOTE
from ad_growth.runtime_config import runtime_config

from ad_growth import __version__

PROTOCOL_VERSION = __version__
SKILL_PATH = "/skills/momcozy-ad-growth/SKILL.md"

BASE_MCP_TOOLS = [
    "compute_monthly_budget_constitution", "calibrate_tcpl_three_step_tool", "run_t6_dual_track_monitor_tool",
    "compile_meta_preflight_and_rules", "audit_meta_object_names_tool", "export_weekly_executive_snapshot",
    "list_config_presets", "apply_config_preset", "save_custom_preset", "delete_custom_preset",
    "get_runtime_config", "update_runtime_config", "import_meta_ads_manager_csv", "ingest_and_analyze_ads",
    "check_sku_profit_and_inventory_gate", "plan_tcpl_80_20_testing_slots", "run_g0_g8_eight_gate_diagnosis",
    "reconcile_third_party_orders_csv", "check_ad_agent_bridge_status", "propose_winning_card_to_ad_agent_staging",
    "enrich_video_or_image_ad", "audit_landing_page_mismatches", "compare_maternal_brands",
    "discover_category_whitespace", "push_feishu_dingtalk_alert", "get_meta_batch_trends",
    "record_executed_ticket_action", "list_action_logs_and_rollbacks", "generate_na_eu_trust_content_pack",
    "audit_creative_four_stage_veto_gate", "generate_amazon_listing_persuasion_chain", "analyze_amazon_search_terms_csv",
    "evaluate_creator_affiliate_detox_csv", "scan_sku_health_sabc_with_degradation", "generate_compliant_influencer_brief",
    "evaluate_geo_did_incrementality_csv", "optimize_hill_marginal_roas_allocation",
    "audit_t4_audience_freshness_and_click_fraud", "run_cross_domain_trigger_hub",
]
V45_MCP_TOOLS = [
    "run_entry_c_micro_cent_radar",
    "build_one_shoot_three_cuts_production_pack",
    "mine_competitor_negative_reviews_to_counter_pack",
    "export_agent_skill_md_bundle",
]
V46_MCP_TOOLS = [
    "list_provider_credentials_readiness",
    "discover_and_inspect_data_connectors",
    "execute_budget_guarded_data_collection",
    "ingest_free_youtube_reddit_voc_to_counter_pack",
    "calculate_data_stack_unit_economics",
]
V47_MCP_TOOLS = [
    "list_available_mcp_toolsets",
    "get_mcp_job_status",
    "cancel_mcp_job",
]
V48_MCP_TOOLS = [
    "scan_offsite_brand_bidding_violations",
    "uncloak_and_attribute_suspicious_ad_url",
    "analyze_competitor_affiliate_landscape",
    "plan_momcozy_affiliate_poaching_counter_offer",
]
V49_MCP_TOOLS = [
    "exa_discover_competitor_affiliates_and_gaps",
    "monid_live_brand_bidding_serp_sweep",
    "tikhub_harvest_youtube_and_creator_signals",
]
V50_MCP_TOOLS = ["run_category_blitz_teardown", "generate_category_whitespace_counter_play"]
V60_MCP_TOOLS = [
    "list_category_strategic_profiles", "upsert_category_profile_and_payer_whitelist",
    "triage_brand_bidding_cases_9markets", "manage_brand_violation_case_and_dossier",
    "analyze_competitor_creative_velocity", "scan_competitor_product_launches",
    "analyze_category_search_pool_and_dislocation", "export_category_12group_wordlist_and_strategy",
]
ALL_MCP_TOOLS = BASE_MCP_TOOLS + V45_MCP_TOOLS + V46_MCP_TOOLS + V47_MCP_TOOLS + V48_MCP_TOOLS + V49_MCP_TOOLS + V50_MCP_TOOLS + V60_MCP_TOOLS
_SECRET_ENV_KEYS = ("SKILL_DISCOVERY_TOKEN", "SESSION_SECRET", "PROXY_API_KEY", "SCRAPECREATORS_API_KEY", "TIKHUB_API_KEY", "MONID_API_KEY", "EXA_API_KEY", "APIFY_API_TOKEN", "FIRECRAWL_API_KEY", "DATAFORSEO_API_KEY", "LITESCRAPE_API_KEY", "MCP_ADMIN_TOKEN", "MCP_OPERATOR_TOKEN", "MCP_GUEST_TOKEN", "AD_GROWTH_MCP_TOKEN")


def _registered_or_contract_tools() -> tuple[list[str], str]:
    module = sys.modules.get("mcp_server")
    try:
        tools = getattr(getattr(module, "mcp", None), "_tool_manager", None)._tools
        if tools:
            return list(tools.keys()), "live_fastmcp_registry"
    except Exception:
        pass
    return list(ALL_MCP_TOOLS), "static_registry_contract"


def _runtime_context() -> dict[str, Any]:
    params = runtime_config.get_params()
    skus = runtime_config.get_skus()
    full = runtime_config.get_full_payload()
    return {
        "active_preset_id": full.get("active_preset_id") or "daily_steady",
        "active_preset_name": full.get("active_preset_name") or "当前预设",
        "ceo_roas_green_min": params.get("ceo_roas_green_min"),
        "ceo_cac_ceiling_rmb": params.get("ceo_cac_ceiling_rmb"),
        "min_inventory_safe_pct": params.get("min_inventory_safe_pct"),
        "evergreen_winner_min_days": params.get("evergreen_winner_min_days"),
        "dedup_shingle_threshold": params.get("dedup_shingle_threshold"),
        "sku_inventory_rate_pct": {sku: row.get("inventory_rate_pct") for sku, row in skus.items()},
    }


def build_skill_manifest(store: Any | None = None) -> dict[str, Any]:
    context = _runtime_context()
    registered_tools, registry_source = _registered_or_contract_tools()
    skill_url = shlex.quote(f"{settings.app_public_origin}{SKILL_PATH}")
    workflows = {
        "category_blitz": {
            "goal": "按钮触发合成演练或预算受控实时证据采集；来源与在投证明区分。",
            "mcp_tools": V50_MCP_TOOLS,
            "write_rule": "turbo_corpus为$0示例；live_tri_key限operator且含预算回执；无Gemini Key显示未知分类，反击草案人工终审。",
        },
        "entry_c_live_radar": {
            "goal": "微成本实时竞品雷达：先全量轻量元数据，再只对常青赢家支付多模态与落地页深拆成本。",
            "api": {"scan": "POST /api/v4/radar/scan", "summary": "GET /api/v4/radar/summary"},
            "mcp_tool": "run_entry_c_micro_cent_radar",
            "cost_contract": ["data_api_calls", "data_api_cost_usd", "estimated_llm_tokens", "estimated_llm_cost_usd", "multimodal_waste_saved_pct"],
            "ssrf_rule": "所有真实出站 URL 必须过 validate_public_http_url / safe_fetch_bytes；内网、127.0.0.1、169.254.0.23 永远拒绝。",
        },
        "one_shot_multi_cut": {
            "goal": "识别一拍多剪母片簇，并交付 6s/15s/30s 三时长反击制作单。",
            "mcp_tool": "build_one_shoot_three_cuts_production_pack",
            "hook_contract": {"english_words_max": 12, "benefit_points_max": 2},
            "compliance_contract": "三条切条逐条过 G1-G4；BLOCKED_VETO 不得进入交付单。",
        },
        "competitor_voc_counter": {
            "goal": "从竞品 1-2 星差评提取 PII 脱敏 verbatim，并按库存/毛利硬闸改派 Momcozy 迎战 SKU。",
            "api": {"summary": "GET /api/v4/voc/summary", "upload": "POST /api/v4/voc/upload-csv"},
            "mcp_tool": "mine_competitor_negative_reviews_to_counter_pack",
            "failure_clusters": ["HEATING_OR_WEIGHT_BURDEN", "BEND_OVER_LEAKAGE", "PARTS_CLEANING_NIGHTMARE", "SUCTION_DROP_OR_MOTOR_FAIL", "NOISE_OFFICE_AWKWARD", "PRICE_WARRANTY_FRICTION"],
        },
        "daily_patrol": {
            "goal": "每日巡检沿用只读诊断、因果增量、T4 人群新鲜度、跨域 Trigger Hub 与人工确认闭环。",
            "mcp_tools": ["run_g0_g8_eight_gate_diagnosis", "run_cross_domain_trigger_hub", "list_action_logs_and_rollbacks"],
            "write_rule": "所有自动度量只做初筛；不得自动写广告账户、发布素材或替代人工终审。",
        },
        "data_hub_budget_router": {
            "goal": "v4.6 Data Hub：先 Discover/Inspect $0 干跑，再在 maxCost、共享免费池、单次/单日熔断内执行采集。",
            "mcp_tools": V46_MCP_TOOLS,
            "cost_contract": ["charged_data_api_cost_usd", "cache_hit", "BLOCKED_MAX_COST_ZERO_LOCK", "BLOCKED_BUDGET_CAP"],
            "ssrf_rule": "验活与采集 Key 只能发往代码内钉死的官方 HTTPS 域名；Vault 明文、掩码与末 4 位不得进入 MCP/Skill 输出。",
        },
        "brand_guard_enforcement": {
            "goal": "抓捕 Momcozy 品牌词付费 SERP 内鬼联盟劫持、仿冒钓鱼、竞对商标侵权与合规截流，并导出 UTF-8-BOM 执法证据。",
            "api": {"scan": "POST /api/v4/brand-guard/scan", "summary": "GET /api/v4/brand-guard/summary", "export": "GET /api/v4/brand-guard/export-evidence-csv"},
            "mcp_tools": ["scan_offsite_brand_bidding_violations", "uncloak_and_attribute_suspicious_ad_url"],
            "cost_contract": ["max_cost_usd", "cost_receipt", "waterfall_trace", "cache_hit", "paid_coverage"],
            "ssrf_rule": "静态剥离默认不联网；allow_network=true 时最多 8 跳，每跳做 trailing-dot 规范化、validate_public_http_url、公网 DNS 校验、已校验 IP 固定连接和压缩响应拒绝。",
        },
        "tri_key_live_autopilot": {
            "goal": "v4.9 三键实时自动驾驶：Exa 语义外链、Monid 0-Markup 付费 SERP、TikHub YouTube 简介扒链，全部受付费钱包与预算闸门保护。",
            "api": {"brand_guard": "POST /api/v4/brand-guard/scan", "competitor_aff": "POST /api/v4/competitor-aff/scan", "policy": "PUT /api/v4/data-hub/policy"},
            "mcp_tools": V49_MCP_TOOLS,
            "cost_contract": ["allow_monid_paid_wallet", "max_cost_zero_lock", "cost_receipt", "BLOCKED_MONID_PAID_WALLET_DISABLED", "FORMAT_VALID_UNVERIFIED"],
            "ssrf_rule": "三键请求只准发往钉死官方域名（api.exa.ai / api.monid.ai / api.tikhub.io），follow_redirects=False，输出零密钥。",
        },
        "competitor_aff_poaching": {
            "goal": "识别竞对站外联盟布局、A10/高佣/权威榜单/Deal 清库异动，并在毛利与库存硬闸内生成挖角反报价。",
            "api": {"scan": "POST /api/v4/competitor-aff/scan", "summary": "GET /api/v4/competitor-aff/summary", "brief": "POST /api/v4/competitor-aff/poach-brief"},
            "mcp_tools": ["analyze_competitor_affiliate_landscape", "plan_momcozy_affiliate_poaching_counter_offer"],
            "cost_contract": ["max_cost_usd", "cost_receipt", "waterfall_trace", "cache_hit", "monid_zero_cost_coverage"],
            "write_rule": "只生成 BD Brief 与证据；不得自动联系媒体、联盟平台、Amazon 或广告账户。",
        },
    }
    return {
        "protocol_version": PROTOCOL_VERSION,
        "skill_path": SKILL_PATH,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mcp_tool_count": len(registered_tools),
        "mcp_tool_registry_source": registry_source,
        "mcp_tools": list(registered_tools),
        "mcp_tool_groups": {
            "planning_budget": ALL_MCP_TOOLS[0:5],
            "runtime_and_data": ALL_MCP_TOOLS[5:22],
            "growth_intelligence": ALL_MCP_TOOLS[22:35],
            "causal_os": ALL_MCP_TOOLS[35:39],
            "v45_live_radar": V45_MCP_TOOLS,
            "v46_data_hub": V46_MCP_TOOLS,
            "v47_mcp_standard_core": V47_MCP_TOOLS,
            "v48_brand_aff_intel": V48_MCP_TOOLS,
            "v49_live_autopilot": V49_MCP_TOOLS,
            "v50_category_blitz": V50_MCP_TOOLS,
            "v60_category_projects": V60_MCP_TOOLS,
        },
        "workflows": workflows,
        "runtime_context": context,
        "auth": {
            "session_cookie": "ad_growth_session",
            "machine_headers": ["X-Skill-Token", "Authorization: Bearer <SKILL_DISCOVERY_TOKEN>"],
            "mcp_headers": ["Authorization: Bearer <MCP_ADMIN_TOKEN|MCP_OPERATOR_TOKEN|MCP_GUEST_TOKEN>", "X-MCP-Token"],
            "query_token_allowed": False,
            "fail_closed_when_auth_enabled": True,
        },
        "mcp_standard": {
            "canonical_mcp_url": CANONICAL_MCP_URL,
            "domain_separation": DOMAIN_SEPARATION_NOTE,
            "toolsets_endpoint_tool": "list_available_mcp_toolsets",
            "async_job_tools": {"status": "get_mcp_job_status", "cancel": "cancel_mcp_job"},
            "heavy_handoff_contract": "45s 有界同步；超时返回 ACCEPTED_ASYNC_RUNNING + job_id；用 get_mcp_job_status(job_id, wait_up_to_sec=15.0) 长轮询取终态。",
            "transports": ["streamable_http", "stdio_remote_proxy", "local_stdio"],
        },
        "workflow_sop_urls": {
            workflow_id: f"/skills/momcozy-ad-growth/workflows/{workflow_id}.md"
            for workflow_id in ("morning-patrol", "competitor-raid", "voc-counter", "causal-arbitration")
        },
        "one_line_connect_commands": {
            "cursor": f"curl -H 'X-Skill-Token: <SKILL_DISCOVERY_TOKEN>' {skill_url}",
            "claude_code": f"curl -H 'Authorization: Bearer <SKILL_DISCOVERY_TOKEN>' {skill_url}",
            "codex": f"curl -H 'X-Skill-Token: <SKILL_DISCOVERY_TOKEN>' {skill_url} -o momcozy-ad-growth-SKILL.md",
            "sage": f"SAGE skill mount {skill_url} --header X-Skill-Token=<SKILL_DISCOVERY_TOKEN>",
        },
        "safety": {
            "decision_support_only": True,
            "auto_write_allowed": False,
            "human_final_review_required_for_publish": True,
            "secret_values_never_embedded": True,
        },
        "store_attached": store is not None,
    }


def render_skill_md(store: Any | None = None) -> str:
    manifest = build_skill_manifest(store)
    ctx = manifest["runtime_context"]
    lines = [
        "---",
        "name: momcozy-ad-growth",
        f"version: {PROTOCOL_VERSION}",
        f"mcp_tools_count: {manifest['mcp_tool_count']}",
        f"active_preset: {ctx['active_preset_id']}",
        "---",
        "",
        "# Momcozy AD-Growth Agent 主协作协议",
        "",
        f"- Protocol Version: `{PROTOCOL_VERSION}`",
        f"- MCP Tools: `{manifest['mcp_tool_count']}`（实时清单见 `/api/v4/skill-manifest`；岗位分包见 `list_available_mcp_toolsets`）",
        f"- Active Preset: `{ctx['active_preset_name']}` / `{ctx['active_preset_id']}`",
        f"- CEO 口径：ROAS 绿灯 `>={ctx['ceo_roas_green_min']}x`，CAC 上限 `¥{ctx['ceo_cac_ceiling_rmb']}`，库存安全锁 `>={ctx['min_inventory_safe_pct']}%`",
        f"- Entry-C 常青门槛：`{ctx['evergreen_winner_min_days']}` 天；一拍多剪 shingle 阈值：`{ctx['dedup_shingle_threshold']}`",
        "",
        "## 认证与密钥边界",
        "",
        "- 浏览器会话使用 HttpOnly Cookie；机器调用只允许 `X-Skill-Token` 或 `Authorization: Bearer <SKILL_DISCOVERY_TOKEN>`。",
        "- 禁止 `?token=` query 传凭证；凭证值永远不会写入本协议、API 响应或日志。",
        "- Web 密钥保险箱单向只写：MCP/SKILL.md 不输出明文、掩码或末 4 位；采集必须先 Inspect 估价再 Run。",
        "- AUTH_ENABLED=true 时无有效会话/凭证 fail-closed。",
        f"- Canonical MCP URL 是 `{CANONICAL_MCP_URL}`；`{AD_AGENT_KB_MCP_URL}` 只属于 AD-Agent 知识库检索，严禁混用。",
        "- 远程 MCP 机器调用使用 `Authorization: Bearer <MCP_OPERATOR_TOKEN>` 或对应角色 Token；SKILL_DISCOVERY_TOKEN 只用于 Skill 发现，不替代 MCP 三角色 RBAC。",
        "",
        "## 长任务异步工单纪律",
        "",
        "1. 默认同步等待预算是 45 秒；`X-MCP-Prefer-Async: true` 可立即转异步。",
        "2. 重型工具超时返回 `ACCEPTED_ASYNC_RUNNING` 与 `job_id`，不是失败。",
        "3. 必须调用 `get_mcp_job_status(job_id, wait_up_to_sec=15.0)` 长轮询；该工具是 `readOnlyHint=True`，宿主可静默轮询。",
        "4. `cancel_mcp_job` 只取消运行中的任务，且需要 operator 或更高角色。",
        "5. 全局最多 4 个重型任务并发；收到 `ERR_MCP_JOB_QUEUE_FULL` 时等待或取消既有任务。",
        "",
        "## 五步强制纪律",
        "",
        "1. 先查 L0 G2 追踪健康与 Trigger Hub 战略冲突。",
        "2. 再跑微美分两级竞品雷达与竞品差评雷达。",
        "3. 严过货盘库存/毛利硬锁，低库存自动改派备选 SKU。",
        "4. 必过 NA/EU 四道 P0 合规否决闸与反商标诋毁门禁。",
        "5. 执行后写入 21 列 Action-Log，等待人工复核与回滚评估。",
        "",
        "## 核心 Workflow 合约",
    ]
    for name, wf in manifest["workflows"].items():
        lines += ["", f"### `{name}`", "", wf["goal"]]
        if "api" in wf:
            lines.append("- API: " + "；".join(f"`{method}`" for method in wf["api"].values()))
        if "mcp_tool" in wf:
            lines.append(f"- MCP: `{wf['mcp_tool']}`")
        if "mcp_tools" in wf:
            lines.append("- MCP: " + ", ".join(f"`{x}`" for x in wf["mcp_tools"]))
        for key in ("cost_contract", "failure_clusters"):
            if key in wf:
                lines.append(f"- {key}: " + ", ".join(f"`{x}`" for x in wf[key]))
        for key in ("hook_contract", "compliance_contract", "ssrf_rule", "write_rule"):
            if key in wf:
                lines.append(f"- {key}: `{wf[key]}`")
    lines += [
        "",
        "## 当前 SKU 库存快照",
        "",
        "```json",
        __import__("json").dumps(ctx["sku_inventory_rate_pct"], ensure_ascii=False, indent=2),
        "```",
        "",
        "## 不可逾越边界",
        "",
        "1. 所有输出均为决策支持，`auto_write_allowed=false`；不得自动写广告账户或发布素材。",
        "2. NA 不得虚构 FDA approved；EU 不得套用美国 Aeroflow/FSA 医保路径，必须切换 CE/MDR/BPA-free/含 VAT 透明价。",
        "3. 不得贬损竞品商标；只对比无商标品类痛点。",
        "4. 婴儿/新生儿出镜或医疗语义必须人工终审。",
    ]
    text = "\n".join(lines) + "\n"
    assert_no_secret_leakage(text, store)
    return text


def render_workflow_md(workflow_id: str, store: Any | None = None) -> str:
    workflows = {
        "morning-patrol": ("Morning Patrol", ["read L0 G2 tracking health", "open Trigger Hub conflicts", "freeze unsafe write impulses", "write Action-Log review queue"]),
        "competitor-raid": ("Competitor Raid", ["scan Entry-C metadata", "deep-dive evergreen winners only", "cluster one-shoot multi-cut topology", "draft compliant 6s/15s/30s counter pack"]),
        "voc-counter": ("VoC Counter", ["upload competitor 1-2 star CSV", "redact PII and preserve verbatim evidence", "route SKU through inventory/margin gate", "attach Amazon 6-8s objection neutralizers"]),
        "causal-arbitration": ("Causal Arbitration", ["run geo-DiD incrementality", "compare platform ROAS against causal iROAS", "apply causal veto over attribution bubbles", "allocate with Hill marginal ROAS guardrails"]),
    }
    if workflow_id not in workflows:
        raise KeyError(workflow_id)
    title, steps = workflows[workflow_id]
    context = _runtime_context()
    lines = [
        "---",
        f"name: momcozy-ad-growth-{workflow_id}",
        f"version: {PROTOCOL_VERSION}",
        "type: workflow-sop",
        "---",
        "",
        f"# {title} SOP State Machine",
        "",
        f"Active preset: `{context['active_preset_id']}`. All output is decision support only; `auto_write_allowed=false`.",
        "",
        "## States",
    ]
    for idx, step in enumerate(steps, start=1):
        nxt = f"S{idx + 1}" if idx < len(steps) else "TERMINAL_HUMAN_REVIEW"
        lines += [
            f"### S{idx} — `{step}`",
            f"- action: execute `{step}` with decision-support outputs only",
            f"- success_transition: `{nxt}`",
            "- failure_transition: `HUMAN_REVIEW`; preserve evidence, never auto-retry external writes",
            "",
        ]
    lines += ["## Terminal gate", "", "`TERMINAL_HUMAN_REVIEW` is mandatory before any publishing, budget edit, catalog edit, or external write."]
    text = "\n".join(lines) + "\n"
    assert_no_secret_leakage(text)
    return text


def assert_no_secret_leakage(text: str, store: Any | None = None) -> None:
    values = []
    for key in _SECRET_ENV_KEYS:
        value = os.getenv(key, "").strip()
        if value:
            values.append((key, value))
    if store is not None:
        from ad_growth.credential_vault import PROVIDER_KEY_SPECS, resolve_secret
        for key in PROVIDER_KEY_SPECS:
            value = resolve_secret(store, key)
            if value:
                values.append((key, value))
    for key, value in values:
        if value in text or (len(value) >= 4 and value[-4:] in text):
            raise ValueError(f"secret leakage blocked for {key}")


def export_agent_skill_md_bundle(base_url: str = "http://127.0.0.1:8100", store: Any | None = None) -> dict[str, Any]:
    markdown = render_skill_md(store)
    manifest = build_skill_manifest(store)
    # Keep the legacy argument callable, but discovery must not trust caller/Host URLs.
    base = settings.app_public_origin
    result = {
        "base_url": base,
        "skill_url": base + SKILL_PATH,
        "skill_markdown": markdown,
        "skill_manifest": manifest,
        "workflows": manifest["workflows"],
        "mcp_tool_count": manifest["mcp_tool_count"],
        "auth_note": "Use X-Skill-Token or Authorization Bearer for machine discovery; query tokens are rejected.",
    }
    assert_no_secret_leakage(__import__("json").dumps(result, ensure_ascii=False))
    return result
