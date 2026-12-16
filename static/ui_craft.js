/* v4.8.1 craft layer: slots, sandbox/live boundary, enum humanizer, progress, drawers, overflow segments */
const ENUM_ZH = Object.fromEntries(`
ACT_IMMEDIATE_PAUSE=立即关停止血|ACT_BID_UP_5_TO_12_PCT=小步提价 +5%~12%|ACT_2H_TROUBLESHOOT=2小时内紧急排障|ACT_FORBID_BUDGET_ADD=冻结追加预算·换钩子|ACT_HOLD_STEADY=保持稳态观察|ANO_SURGE=消耗超速激增|ANO_FRONT_LOAD=14点前消耗过载|ANO_STALL=消耗异常骤停|ANO_NIGHT_SPIKE=凌晨00-06点异常跑量
PASS_PRELIMINARY_SCREEN=初筛通过·待人工确认|HUMAN_FINAL_REVIEW_REQUIRED=需人工终审签字|BLOCKED_VETO=P0 红线硬否决|REVISE_REQUIRED=需按建议修订|BLOCKED_COMPLIANCE_VETO=合规红线阻断·禁止外发|P0_AFFILIATE_TM_HIJACK=P0 联盟商标劫持|P0_COMPETITOR_TM_INFRINGEMENT=P0 竞对商标侵权|P0_COPYCAT_PHISHING=P0 仿冒钓鱼|P1_COUPON_PARASITE_ARBITRAGE=P1 优惠券寄生套利|P1_UNATTRIBUTED_BRAND_INTERCEPT_REVIEW=P1 未归因品牌截流复核|P2_COMPETITOR_CONQUEST_LEGAL=P2 合法竞品截流
PASS_OFFICIAL_OR_AUTHORIZED=官方/授权放行|SELF_OFFICIAL=官方自投|AUTHORIZED_PARTNER=授权伙伴|AMAZON_OFFICIAL_STORE=亚马逊官方店|TM_CORE=核心商标词|TM_PLUS_COUPON=商标+优惠词|TM_SKU=商标+SKU 词|AMAZON_OFFSITE_A10_BLITZ=A10 站外冲榜|HIGH_COMMISSION_CREATOR_LOCK=高佣锁客|EDITORIAL_AUTHORITY_GAP=权威榜单缺口|DEAL_SITE_INVENTORY_DUMP=券站清库|POACH_FEASIBLE_OUTBID=可出价挖角|POACH_BY_HIGHER_AOV_AND_CONVERSION=高客单高转化挖角|EDITORIAL_AUTHORITY=权威榜单|BRAND_KEYWORD_CROWDING_OUT=品牌词挤出|ORGANIC_CANNIBALIZATION=自然流蚕食|INFINITE_OVERATTRIBUTION=归因无限放大
PENDING_REVIEW=待复核|ROLLBACK_REQUIRED=需回滚|ROLLED_BACK=已回滚|COMPLETED=已完成|FAILED=失败|PARTIAL_SUCCESS=部分成功|OK=正常|UNKNOWN=未知|CACHE_HIT=缓存命中|CACHE_HIT_ROWS_UNAVAILABLE=缓存命中但行数据不可用|NO_DATA_TARGET_UNAVAILABLE=目标无公开数据|NON_PAID_ROWS_EXCLUDED=已剔除未付费行|CORRUPT_SNAPSHOT=快照损坏|ACCEPTED_ASYNC_RUNNING=后台任务执行中
NEGATIVE_EXACT_BAYES=贝叶斯否定精确|HARVEST_EXACT=收割精确|EXPAND_PHRASE_BROAD=扩展广泛匹配|OBSERVE_HOLD=观察持有|UNDER_14D_LOW_CONFIDENCE=不足14天·低置信|MATURE_14D_PLUS=14天+成熟窗口|TOP3_CANNIBALIZATION_DOWNSHIFT=Top3 自蚕食降档|PAID_SEARCH_COMPARISON_ARB=付费搜索对比仲裁|WHITELIST_SPARK_SCALE=白名单 Spark 加码|WATCH_HOOK_OPTIMIZE=观察钩子整改|DETOX_ELIMINATE=淘汰排毒
FRESH_0D=今日已刷新|STALE_WARN_1_3D=1-3天待刷新|P0_GLOBAL_EXCLUSION_BLOCK=全站排除包过期阻断|P1_POSITIVE_PACK_FROZEN=正向人群包冻结|P0_CLICK_FRAUD_SUSPECTED=疑似点击欺诈 P0|CLEAN_TRAFFIC=流量干净|NO_ACTION_REQUIRED=无需动作|WATCH_HOURLY_TRAFFIC_AND_PLACEMENT_MIX=观察小时流量与版位|FREEZE_BID_ESCALATION_EXPORT_EVIDENCE_APPEAL_INVALID_CLICKS=冻结提价·导出证据申诉|ROUTE_TO_BRAND_LEGAL_BUY_BOX_PROTECTION=转品牌法务·Buy Box 防护|SIG1_STAT_OUTLIER=统计异常离群|SIG2_MORNING_EXHAUSTION=上午消耗耗尽|SIG3_09_11_SPIKE=09-11点点击激增
E01_REFUND=退款|E01_REFUND_HIGH_RETURN=高退款|E03_RECENT_30D_BUYER=近30天买家|E03_RECENT_BUYER=近期买家|NEG_FEEDBACK=差评反馈|NEG_FEEDBACK_COMPLAINT=差评投诉|POSITIVE_SEED=正样本种子|POSITIVE_SEED_LOOKALIKE=正样本相似人群|NO_HIJACK=无跟卖|P0_LISTING_HIJACK_ALERT=未授权跟卖 P0|P2_TRAFFIC_WATCH=流量观察
FULL_SABC=完整 S/A/B/C 分级|DEGRADED_VELOCITY_ONLY=降级仅动销|PROVISIONAL_V1=临时分级 V1|PROVISIONAL_V2=临时分级 V2|HEALTHY_STOCK=库存健康|LOW_STOCK_ALERT=低库存告警|WATCH_STOCK=库存观察|OVERSTOCK_ALERT=超储告警|OVERSTOCK_WATCH=超储观察|FORBID_PRICE_CUT_USE_GWP=禁止降价·改用 GWP|STANDARD_MARGIN_DEFENSE=标准毛利防御|COGS_OR_GROSS_MARGIN=毛利口径|INVENTORY_DOS_OR_RATE=库存周转
RC_L0_TRACKING_CORRUPTION=根因·L0 追踪失真|RC_MARGIN_REDLINE=根因·毛利红线|RC_SUPPLY_STOCKOUT_GUARD=根因·库存断货护栏|TIER1_COMPLIANCE=T1 合规|TIER2_SAFETY_TRACKING_DEFENSE=T2 安全/追踪/反欺诈|TIER3_INVENTORY_MARGIN=T3 库存毛利|TIER4_GROWTH_CAUSAL_OPT=T4 增长/因果优化|SCALE_VS_LOW_INVENTORY=放量 vs 低库存|RESTOCK_SCALE_VS_CLEARANCE_LOW_MARGIN=补货放量 vs 清仓低毛利
PLATFORM_ROAS_VS_CAUSAL_IROAS=平台 ROAS vs 因果 iROAS|CAUSAL_CONFIDENCE_VS_SCALING=因果置信 vs 放量|TIER3_INVENTORY_GT_TIER4_GROWTH=库存优先于增长|TIER3_MARGIN_REDLINE_GT_TIER4_GROWTH=毛利红线优先于增长|CAUSAL_INCREMENTALITY_VETOES_PLATFORM_ATTRIBUTION=因果增量否决平台归因|INSUFFICIENT_CAUSAL_EVIDENCE_BLOCKS_SCALE=因果证据不足禁止放量|APPROVED_CONTROLLED_SCALE=允许受控放量|FREEZE_ATTRIBUTION_BUBBLE=冻结归因泡沫|HOLD_INSUFFICIENT_EVIDENCE=证据不足观察|INSUFFICIENT_GEO_PAIRS=有效 geo 配对数不足|CONFIDENCE_BELOW_95PCT=置信度低于95%|IROAS_BELOW_1_50=iROAS 低于1.5|NON_PARALLEL_PRE_TREND_GE_4PP=平行趋势差≥4pp|HOLDOUT_CONTAMINATED=对照组污染
P0_2D_ROAS_STOPLOSS=P0·2日 ROAS 止损|P0_CIRCUIT_BREAKER=P0·熔断|P0_HALT_FROZEN=P0·熔断冻结|P0_L4_FUNNEL_LEAK=P0·L4 漏斗漏损|P1_GRADUATE_WINNER=P1·测试赢家毕业|P1_L3_CREATIVE_FATIGUE=P1·素材疲劳|P1_L3_WEAK_3S_HOOK=P1·3秒钩子偏弱|P1_L4_LPV_DROP=P1·LPV 到达下滑|P1_OGSM_MARGIN_GATE=P1·渠道毛利未达|P2_DAY7_FAIR_SHARE_KILL=P2·Day7 淘汰|LOCKED_LEARNING_GUARD=学习期锁定
L1_OBSERVE_ONLY=L1 仅观察|L1_KEEP_STEADY=L1 保持稳定|L1_FREEZE_ALL_WRITES=L1 冻结全部写入|L1_NOTIFY_ONLY=L1 仅通知|L2_HUMAN_APPROVAL=L2 人工审批|L2_GUARDED_AUTO=L2 受控自动|L2_IMMEDIATE_PAUSE=L2 立即暂停|L2_PAUSE_UNDERPERFORMER=L2 暂停低效|L2_TECH_SPEED_FIX=L2 技术提速修复|L2_GRADUATE_80_SCALING=L2 晋级80%放量|L2_HOOK_SWAP_ITERATION=L2 换钩子迭代|L2_PARALLEL_ITERATION=L2 并行迭代|L2_CIRCUIT_BREAKER=L2 熔断|L3_SAFE_AUTO=L3 安全自动
MATCHES=一致|MISMATCH=不一致|HIGH_FDA_RISK=高 FDA 风险|high_fda_medical_risk=医疗高风险|BREAKS_INSURANCE_PATH=医保路径断裂|BREAKS_OFFER=优惠断裂|BREAKS_PAIN_POINT=痛点不匹配|DEAD_LINK=死链|G2_HEALTHY=L0 G2 正常|G2_P0_HALT_TRIGGERED=L0 熔断|G2_WARNING_WATCH=L0 观察|META_OVER_REPORTING=Meta 高报|META_UNDER_REPORTING=Meta 低报
VERIFIED_OK=验活通过|AUTH_REJECTED_401_403=鉴权被拒 401/403|FORMAT_INVALID_TOO_SHORT=格式过短|FORMAT_INVALID_WHITESPACE=含空白字符|FORMAT_INVALID_REQUIRES_LOGIN_PASSWORD_COLON=需 login:pass 格式|FORMAT_VALID_NETWORK_OFFLINE=格式有效·网络离线|UNCONFIGURED=未配置|ALLOW_FREE=免费额度内放行|QUOTA_EXHAUSTED_WILL_WATERFALL=配额耗尽·将瀑布降级|WARN_PRICE_TRAP=单价陷阱告警|ALLOW_WITHIN_CAP=熔断上限内放行
BLOCKED_MAX_COST_ZERO_LOCK=触发 maxCost=$0 硬锁|BLOCKED_MAX_COST_ZERO_QUOTA_REACHED=免费池耗尽·阻止付费降级|BLOCKED_BUDGET_CAP=超预算熔断上限|BLOCKED_PER_RUN_CAP=超单次预算上限|BLOCKED_DAILY_WORKSPACE_CAP=超单日工作区上限|BLOCKED_MAX_COST_CAP=超单次 maxCost 上限|BLOCKED_UPSTREAM_CONTRACT_INVALID=上游回执校验失败|BLOCKED_SSRF_GUARD=SSRF 防护拦截|PAID_SERP_SKIPPED_MAX_COST_ZERO=付费 SERP 已按 $0 硬锁跳过|LIVE_PROVIDER_UNAVAILABLE_NO_PAID_SERP_KEY=未配付费 SERP Key|LIVE_PROVIDER_UNAVAILABLE_REPLAY_ONLY=仅离线回放|BLOCKED_MONID_PAID_WALLET_DISABLED=Monid 付费钱包已关闭|FORMAT_VALID_UNVERIFIED=格式有效·未联网验证|LIVE_PROVIDER_UNAVAILABLE_NO_KEYS=未配置实时提供商密钥|BLOCKED_MONID_SERP_UNCONFIGURED=Monid SERP 参数未配置|BLOCKED_MONID_PAID_WALLET_DISABLED=Monid 付费钱包已关闭
demo_baseline=内置示例基准|explicit_demo_baseline=内置示例基准|sample_builtin=内置样本基线|deterministic_replay=确定性回放|uploaded_csv=实测上传|uploaded_t6_csv=实测 T6 CSV|derived_from_meta_csv=衍生自 Meta 实测|live_provider=实采上游|live_exa_semantic=Exa 实时语义外链|live_monid_paid_serp=Monid 实时 Google 竞价|live_tikhub_youtube=TikHub YouTube 简介实测|live_exa_contents=Exa 落地页提取|blocked_before_provider_call=预算阻断·未调用 Provider|mcp_csv_path=MCP CSV|GREEN_HEALTHY=健康达标|YELLOW_WATCH=黄色观察|RED_CRITICAL=红色警戒|G0_G2_HEALTHY=L0 G2 健康|HEALTHY_HOLD=健康持有|PACE_GREEN_NORMAL=进度正常|PACE_AMBER_UNDERSPEND=进度偏慢·琥珀预警|PACE_RED_OVERSPEND=进度超支·红色预警|ROI_GREEN_TARGET_MET=ROI 达标|ROI_ORANGE_WATCH=ROI 观察|ROI_RED_BLEEDING=ROI 失血|NA_META_SCALE_M5=NA Meta 放量 M5|NA_META_TEST_M9=NA Meta 测新 M9|NA_TT_SHOP_M5=NA TikTok Shop M5|EU_DE_META_AIR1=EU DE Meta Air1|PUBLISH_OK=可发布|PUBLISH_BLOCKED=禁止发布|RC_AMAZON_HARVEST_TERM=根因·Amazon 收割词|RC_AMAZON_WASTE_OR_CANNIBAL=根因·Amazon 浪费或自蚕食|RC_BRAND_AFF_HIJACK=根因·联盟劫持|RC_BRAND_TM_OR_COPYCAT=根因·商标侵权或仿冒|RC_CAUSAL_APPROVED_SCALE=根因·因果增量通过|RC_CAUSAL_ATTRIBUTION_BUBBLE=根因·归因泡沫|RC_CLICK_FRAUD=根因·点击欺诈|RC_COMPLIANCE_VETO=根因·合规一票否决|RC_CREATOR_ATTRIBUTION_LEAK=根因·达人归因漏单|RC_CREATOR_WHITELIST_SCALE=根因·达人白名单放量|RC_LISTING_HIJACK=根因·未授权跟卖|RC_META_CHANNEL_ROAS_TARGET=根因·渠道 ROI 未达|RC_META_P0_SAFETY=根因·Meta 安全止损|RC_META_SCALING_WINNER=根因·Meta 赢家放量|RC_T4_EXCLUSION_STALE=根因·T4 排除包过期|RC_T4_POSITIVE_PACK_FROZEN=根因·T4 正向包冻结|RC_T6_EFFICIENT_UNDERSPEED=根因·T6 优效欠速|RC_T6_PACE_ANOMALY=根因·T6 进度异常
`.trim().split(/[|\n]+/).map(pair => { const i = pair.indexOf("="); return [pair.slice(0, i).trim(), pair.slice(i + 1).trim()]; }));
const ENUM_PREFIX = /^(?:ACT_|ANO_|RC_|BLOCKED_|PASS_|HUMAN_|REVISE_|P0_|P1_|P2_|TIER\d|L[123]_|G\d_|SIG\d_|E0\d_|CACHE_|PARTIAL_|FAILED|OK$|UNCONFIGURED|VERIFIED_|AUTH_|FORMAT_|QUOTA_|ALLOW_|WARN_|NO_DATA_|NON_PAID_|CORRUPT_|PAID_SERP_|LIVE_PROVIDER_|UNCLOAK_|UNKNOWN_|UPSTREAM_|NO_ACTION_|SAMPLE_|DEFAULT_)/;
function fallbackEnum(tok) {
  if (/^ACT_/.test(tok)) return "执行动作（人工复核）";
  if (/^ANO_/.test(tok)) return "进度异常（人工复核）";
  if (/^BLOCKED_/.test(tok)) return "已被风控闸门阻断";
  if (/^(P0|P1|P2)_/.test(tok)) return tok.slice(0, 2) + " 业务告警";
  if (/^RC_/.test(tok)) return "根因待核查";
  if (/^TIER/.test(tok)) return "风险分层";
  if (/^L[123]_/.test(tok)) return "自动化规范动作";
  return "待人工复核";
}
function humanizeCode(code) {
  const raw = String(code ?? "").trim();
  if (!raw) return "";
  if (ENUM_ZH[raw]) return ENUM_ZH[raw]; if (ENUM_ZH[raw.toLowerCase()]) return ENUM_ZH[raw.toLowerCase()];
  const phrase = raw.replace(/\bexplicit demo baseline\b/gi, "内置示例基准").replace(/\bdemo_baseline\b/gi, "内置示例基准").replace(/\bhigh_fda_medical_risk\b/gi, "医疗高风险");
  return phrase.replace(/\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b/g, tok => ENUM_ZH[tok] || ENUM_ZH[tok.toLowerCase()] || fallbackEnum(tok));
}
function humanizeText(text, aggressive = false) {
  const phrase = String(text ?? "").replace(/\bexplicit demo baseline\b/gi, "内置示例基准").replace(/\bdemo_baseline\b/gi, "内置示例基准").replace(/\bhigh_fda_medical_risk\b/gi, "医疗高风险");
  return phrase.replace(/\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b/g, tok => (ENUM_ZH[tok] || ENUM_ZH[tok.toLowerCase()] || (SKU_TOKENS.has(tok) ? tok : (aggressive || ENUM_PREFIX.test(tok) ? fallbackEnum(tok) : tok))));
}
function craftEl(tag, cls, text) { const el = document.createElement(tag); if (cls) el.className = cls; if (text !== undefined && text !== null) el.textContent = String(text); return el; }
const SLOT_LABELS = { na_main: "NA 北美", eu_main: "EU 欧洲", sandbox: "沙盒演练" }, SLOT_STORAGE_KEY = "adg_workspace_slot";
const SKU_TOKENS = new Set(["M5", "M9", "AIR_1", "V2", "S12_PRO", "JELLY_BRA"]);
function validSlot(v) { return ["na_main", "eu_main", "sandbox"].includes(v) ? v : "na_main"; } function readSavedSlot() { try { return validSlot(sessionStorage.getItem(SLOT_STORAGE_KEY) || "na_main"); } catch (_) { return "na_main"; } }
let workspaceSlot = readSavedSlot(), activeCraftOp = null, craftOpSeq = 0, activeSegMenu = null, sanitizeScheduled = false;
let lastPrescription = { key: "", at: 0 };
function syncSlotButtons() { document.querySelectorAll("#workspace-slot-seg .seg-item").forEach(btn => btn.classList.toggle("active", btn.dataset.slot === workspaceSlot)); }
function buildWorkspaceHeaders(base) { const headers = new Headers(base || {}); if (!headers.has("X-ADG-Workspace")) headers.set("X-ADG-Workspace", workspaceSlot); return headers; }
function applyDemoBadges(demo) {
  const nodes = document.querySelectorAll("main .pill.err, main .pill.warn");
  if (!demo) { nodes.forEach(el => { if (el.textContent.startsWith("[示例演练] ")) el.textContent = el.textContent.slice(7); }); return; }
  nodes.forEach(el => { if (el.closest(".spec-card, #workspace-banner")) return; if (!el.textContent.startsWith("[示例演练] ")) el.textContent = "[示例演练] " + el.textContent; });
}
function renderWorkspaceBanner(status) {
  const box = document.getElementById("workspace-banner");
  if (!box || !status) return;
  const mode = status.mode || "DEMO_SANDBOX", slot = status.slot || workspaceSlot, slotLabel = SLOT_LABELS[slot] || slot;
  document.body.dataset.workspaceMode = mode; document.body.dataset.workspaceSlot = slot;
  box.replaceChildren(); box.hidden = false;
  if (mode === "DEMO_SANDBOX") {
    box.className = "workspace-banner ws-demo";
    const btn = craftEl("button", "btn-pill outline-blue sm", "上传首份实测表"); btn.type = "button"; btn.addEventListener("click", focusFirstUpload);
    box.append(craftEl("span", "pill warn", "演练沙盒模式"), craftEl("span", "ws-banner-text", "当前为内置基准样本，仅供流程推演，切勿据此直接关停线上广告"), craftEl("span", "ws-slot-hint", `当前槽位：${slotLabel}`), btn);
    applyDemoBadges(true); return;
  }
  const age = Number(status.age_hours);
  const ageText = Number.isFinite(age) ? (age < 1 ? "不足 1 小时前" : `${Math.round(age)} 小时前`) : "刚刚";
  const stale = Boolean(status.is_stale_72h);
  box.className = `workspace-banner ws-live${stale ? " ws-stale" : ""}`;
  box.append(craftEl("span", "pill ok ws-freshness", `实测生产数据 · 更新于 ${ageText}`), craftEl("span", "ws-slot-hint", `当前槽位：${slotLabel}`));
  if (stale) box.append(craftEl("span", "pill warn ws-stale-text", `数据已陈旧（${Math.max(1, Math.round(age / 24))} 天前上传 · 关停或调价前请先更新报表）`));
  applyDemoBadges(false);
}
async function refreshWorkspaceStatus() { try { const resp = await window.fetch("/api/v4/workspace-status"); if (!resp.ok) return null; const status = await resp.json(); renderWorkspaceBanner(status); return status; } catch (_) { return null; } }
function focusFirstUpload() {
  if (typeof switchView === "function") switchView("tickets");
  if (typeof switchSub02 === "function") switchSub02("g0g8", document.querySelector("#sub-02-seg > .seg-item"));
  setTimeout(() => { enhanceUploadDrawers(); const tray = document.getElementById("meta-dropzone"); const body = tray?.querySelector(".data-drawer-body"); if (body && body._craftOpen) body._craftOpen(); tray?.scrollIntoView({ behavior: "smooth", block: "center" }); }, 40);
}
function refreshCurrentViewData() {
  refreshWorkspaceStatus();
  const call = name => { try { if (typeof window[name] === "function") window[name](); } catch (_) { /* hidden view */ } };
  const view = (typeof activeView === "string") ? activeView : "brief";
  const shown = id => { const el = document.getElementById(id); return Boolean(el && el.offsetParent !== null && getComputedStyle(el).display !== "none"); };
  const map = { brief: [["sub-01-overview", "refreshLeftBrain"], ["sub-01-trigger", "refreshTriggerHub"], ["sub-01-causal", "refreshCausalSummary"]],
    tickets: [["sub-02-g0g8", "refreshLeftBrain"], ["sub-02-t6", "refreshT6Monitor"], ["sub-02-preflight", "refreshPreflight"], ["sub-02-actionlog", "refreshActionLogs"], ["sub-02-amazonppc", "refreshAmazonPpc"], ["sub-02-defense", "refreshDefenseSummary"], ["sub-02-brandguard", "refreshBrandGuard"]],
    category: [["sub-03-matrix", "loadCategoryIntel"], ["sub-03-compliance", "refreshComplianceLogs"], ["sub-03-radar", "refreshRadarSummary"], ["sub-03-voc", "refreshVocSummary"]],
    planner: [["sub-04-slots", "refreshLeftBrain"], ["sub-04-budget", "refreshBudgetConstitution"], ["sub-04-tcpl", "refreshTCPLCalibrator"], ["sub-04-skuhealth", "refreshSkuHealth"], ["sub-04-creators", "refreshCreators"], ["sub-04-competitor-aff", "refreshCompetitorAff"]], config: [["sub05-panel-params", "loadRuntimeConfig"], ["sub05-panel-datahub", "refreshDataHubConsole"]] };
  let fired = false;
  for (const [id, fn] of (map[view] || [])) if (shown(id)) { call(fn); fired = true; }
  if (!fired && ["brief", "tickets", "planner"].includes(view)) call("refreshLeftBrain");
}
function setWorkspaceSlot(slot, btn) {
  workspaceSlot = validSlot(slot);
  try { sessionStorage.setItem(SLOT_STORAGE_KEY, workspaceSlot); } catch (_) { /* private mode */ }
  syncSlotButtons(); if (btn) btn.classList.add("active");
  const slotHint = document.querySelector("#workspace-banner .ws-slot-hint");
  if (slotHint) slotHint.textContent = `当前槽位：${SLOT_LABELS[workspaceSlot]}`;
  refreshCurrentViewData();
  if (typeof showToast === "function") showToast(`已切换至${SLOT_LABELS[workspaceSlot]}工作区`);
}
function errorPrescription(err, context) {
  const code = String(err?.code || err?.status || ""), msg = String(err?.message || "");
  if (code === "401") return { cls: "warn", title: "登录状态已过期", body: "请重新登录后再试，当前操作未写入任何数据。", steps: ["从右上角账号菜单退出登录", "重新登录后回到原面板重试"] };
  if (code === "403") return { cls: "warn", title: "当前角色无写入权限", body: "访客角色为只读；服务端已按最小权限拦截本次写入。", steps: ["切换到 Operator 或 Admin 账号", "只读场景可继续查看与导出"] };
  if (code === "429") return { cls: "warn", title: "操作过于频繁，已触发限流", body: "为重扫描与登录安全，请等待约 1 分钟后再试。", steps: ["等待 60 秒后重试", "避免连续点击同一扫描按钮"] };
  if (code.startsWith("BLOCKED")) return { cls: "err", title: "预算 / 合规熔断已拦截", body: `系统按红线拦截：${humanizeText(code)}${msg ? " · " + humanizeText(msg) : ""}，本次未产生扣费或写入。`, steps: ["到「参数口径 → 数据源路由」核对单日 $5 / 单次上限与白嫖锁", "或降低扫描量后重试"] };
  if (err?.name === "AbortError") return null;
  return { cls: "warn", title: "网络或服务暂时不可用", body: `${context ? context + "：" : ""}请求未完成，未产生写入与费用。`, steps: ["检查网络连接后重试", "如持续失败，请刷新页面或联系管理员"] };
}
function craftFeedbackStack() {
  let stack = document.getElementById("craft-feedback-stack");
  if (!stack) { stack = craftEl("div", "craft-feedback-stack"); stack.id = "craft-feedback-stack"; document.body.appendChild(stack); }
  return stack;
}
function showErrorPrescription(err, context = "") {
  const p = errorPrescription(err, context); if (!p) return;
  const key = p.title + "|" + String(err?.code || err?.status || ""), now = Date.now();
  if (lastPrescription.key === key && now - lastPrescription.at < 1400) return;
  lastPrescription = { key, at: now };
  const card = craftEl("div", `craft-prescription ${p.cls}`); card.setAttribute("role", "alert");
  const head = craftEl("div", "craft-prescription-head"), close = craftEl("button", "btn-pill sm craft-prescription-close", "关闭");
  close.type = "button"; close.addEventListener("click", () => card.remove());
  head.append(craftEl("strong", "", p.title), close);
  const steps = craftEl("ol", "craft-prescription-steps"); p.steps.forEach(s => steps.append(craftEl("li", "", s)));
  card.append(head, craftEl("div", "craft-prescription-body", p.body), steps);
  craftFeedbackStack().prepend(card); setTimeout(() => card.remove(), 15000);
}
const HEAVY_ROUTES = [
  ["/api/upload-meta-csv", "Meta 报表 CSV 解析与诊断", "预估 API 花费：$0（本地解析）"], ["/api/upload-orders-csv", "L0 三方订单对账", "预估 API 花费：$0（本地解析）"],
  ["/api/upload-csv", "竞品广告 CSV 拆解", "预估 API 花费：≈ $0.002–$0.01"], ["/api/v4/radar/scan", "Entry-C 两级漏斗扫描", "预估 API 花费：≈ $0.0015–$0.02"],
  ["/api/v4/voc/upload-csv", "竞品差评 VoC 解析", "预估 API 花费：$0（本地解析）"], ["/api/v4/brand-guard/scan", "品牌词违规竞价扫描", "预估 API 花费：≈ $0.0002–$0.02"],
  ["/api/v4/brand-guard/uncloak", "单 URL 逐跳解包", "预估 API 花费：≈ $0"], ["/api/v4/brand-guard/upload-csv", "品牌词 SERP CSV 解析", "预估 API 花费：$0"],
  ["/api/v4/competitor-aff/scan", "竞对 Aff 布局扫描", "预估 API 花费：≈ $0.001–$0.05"], ["/api/v4/competitor-aff/upload-csv", "竞对 Aff 触点 CSV 解析", "预估 API 花费：$0"],
  ["/api/v4/content/generate", "NA/EU 双轨内容工厂生成", "预估 API 花费：≈ $0.0005–$0.003 LLM"], ["/api/v4/compliance/audit", "四道 P0 合规审计", "预估 API 花费：$0"],
  ["/api/v4/amazon-ppc/upload-csv", "Amazon 搜索词 CSV 解析", "预估 API 花费：$0"], ["/api/v4/sku-health/upload-csv", "SKU 健康 CSV 解析", "预估 API 花费：$0"],
  ["/api/v4/creators/upload-csv", "达人 NetCVR CSV 解析", "预估 API 花费：$0"], ["/api/v4/causal/upload-geo-csv", "geo-DiD CSV 解析", "预估 API 花费：$0"],
  ["/api/v4/defense/upload-audience-csv", "T4 人群包上传", "预估 API 花费：$0"], ["/api/v4/defense/upload-fraud-csv", "点击欺诈雷达上传", "预估 API 花费：$0"],
  ["/api/v4/t6-upload-csv", "T6 实测 CSV 解析", "预估 API 花费：$0"], ["/api/v4/data-hub/run", "数据路由采集执行", "预估 API 花费：受 maxCost 硬锁限制"],
  ["/api/v4/data-hub/social-voc-ingest", "$0 社媒 VoC 拉取", "预估 API 花费：$0 · 通常 5–15 秒"], ["/api/inspect-media", "多模态视频抽帧 / 转写", "预估 API 花费：≈ $0.0003–$0.003"],
];
function matchHeavyRoute(url, method) {
  if (String(method || "GET").toUpperCase() !== "POST") return null;
  const u = String(url || "");
  for (const [path, label, cost] of HEAVY_ROUTES) if (u.includes(path)) return { path, label, cost };
  return null;
}
function startCraftProgress(label, cost) {
  const id = "craft-op-" + (++craftOpSeq), controller = new AbortController(), card = craftEl("div", "craft-progress-card");
  card.id = id; card.setAttribute("role", "status");
  const head = craftEl("div", "craft-progress-head"); head.append(craftEl("strong", "", label), craftEl("span", "pill blue craft-cost", cost));
  const meta = craftEl("div", "craft-progress-meta"), stage = craftEl("span", "craft-stage", `${label} · 已发送请求，等待响应…`), elapsed = craftEl("span", "craft-elapsed mono num", "0.0s");
  meta.append(stage, elapsed);
  const barTrack = craftEl("div", "craft-progress-bar"), bar = craftEl("span"); barTrack.append(bar);
  const actions = craftEl("div", "craft-progress-actions"), cancel = craftEl("button", "btn-pill sm craft-cancel", "取消"); cancel.type = "button"; actions.append(cancel);
  card.append(head, meta, barTrack, actions); craftFeedbackStack().prepend(card);
  const started = performance.now();
  const timer = setInterval(() => {
    const sec = (performance.now() - started) / 1000;
    elapsed.textContent = `${sec.toFixed(1)}s`;
    if (sec > 3) stage.textContent = `${label} · 耗时较长，仍在安全执行；可随时取消`;
    else if (sec > 0.8) stage.textContent = `${label} · 正在执行专项解析与上游校验…`;
    bar.style.width = `${Math.min(88, 8 + sec * 14)}%`;
  }, 100);
  const stop = () => clearInterval(timer);
  cancel.addEventListener("click", () => { controller.abort(); stop(); card.dataset.cancelled = "1"; stage.textContent = `${label} · 已取消本次操作`; cancel.disabled = true; cancel.textContent = "已取消"; bar.style.width = "0%"; });
  let disposed = false;
  return { id, label, controller,
    finish() { if (disposed || controller.signal.aborted) return; stop(); stage.textContent = `${label} · 处理完成`; bar.style.width = "100%"; cancel.hidden = true; },
    fail() { if (disposed) return; stop(); stage.textContent = `${label} · 执行失败，已生成自愈提示`; cancel.hidden = true; },
    cancelled() { stop(); card.dataset.cancelled = "1"; stage.textContent = `${label} · 已取消本次操作`; cancel.disabled = true; cancel.textContent = "已取消"; },
    disposeSoon() { if (disposed) return; disposed = true; setTimeout(() => card.remove(), controller.signal.aborted ? 900 : 1800); } };
}
function wrapHeavyFunction(name, label, cost) {
  const orig = window[name];
  if (typeof orig !== "function" || orig.__craftWrapped) return;
  const wrapped = async function (...args) {
    const op = startCraftProgress(label, cost); activeCraftOp = op;
    try { const result = await orig.apply(this, args); if (!op.controller.signal.aborted) op.finish(); return result; }
    catch (err) {
      if (err && err.name === "AbortError") { op.cancelled(); if (typeof showToast === "function") showToast(`${label}已取消`); return undefined; }
      op.fail(); showErrorPrescription(err, label); return undefined;
    } finally { if (activeCraftOp === op) activeCraftOp = null; op.disposeSoon(); }
  };
  wrapped.__craftWrapped = true; window[name] = wrapped;
}
const WRAP_TARGETS = {
  runEntryCScanUI: ["Entry-C 两级漏斗扫描", "预估 API 花费：≈ $0.0015–$0.02"], scanBrandGuardUI: ["品牌词违规竞价扫描", "预估 API 花费：≈ $0.0002–$0.02"],
  runBrandGuardUncloak: ["单 URL 逐跳解包", "预估 API 花费：≈ $0"], scanCompetitorAffUI: ["竞对 Aff 布局扫描", "预估 API 花费：≈ $0.001–$0.05"],
  generateTrustContentPackUI: ["NA/EU 双轨内容工厂生成", "预估 API 花费：≈ $0.0005–$0.003 LLM"], uploadVocCsvFile: ["竞品差评 VoC 解析", "预估 API 花费：$0"],
  uploadMetaFileObject: ["Meta 报表 CSV 解析与诊断", "预估 API 花费：$0"], uploadOrdersFileObject: ["L0 三方订单对账", "预估 API 花费：$0"],
  uploadT6Csv: ["T6 实测 CSV 解析", "预估 API 花费：$0"], uploadAmazonPpcCsv: ["Amazon 搜索词 CSV 解析", "预估 API 花费：$0"],
  uploadSkuHealthCsv: ["SKU 健康 CSV 解析", "预估 API 花费：$0"], uploadCreatorCsv: ["达人 NetCVR CSV 解析", "预估 API 花费：$0"],
  uploadGeoCsv: ["geo-DiD CSV 解析", "预估 API 花费：$0"], uploadAudienceCsv: ["T4 人群包上传", "预估 API 花费：$0"],
  uploadFraudCsv: ["点击欺诈雷达上传", "预估 API 花费：$0"], uploadBrandGuardCsv: ["品牌词 SERP CSV 解析", "预估 API 花费：$0"],
  uploadCompetitorAffCsv: ["竞对 Aff 触点 CSV 解析", "预估 API 花费：$0"], runSocialVocIngest: ["$0 社媒 VoC 拉取", "预估 API 花费：$0 · 通常 5–15 秒"],
  runComplianceAuditUI: ["四道 P0 合规审计", "预估 API 花费：$0"],
};
function installFetchWrapper() {
  if (typeof window === "undefined" || !window.fetch) return;
  const nativeFetch = window.fetch.bind(window);
  window.fetch = async function (input, init = {}) {
    const url = typeof input === "string" ? input : (input && input.url) || "", method = String((init && init.method) || (input && input.method) || "GET").toUpperCase();
    const nextInit = { ...(init || {}) };
    nextInit.headers = (url.startsWith("/") || url.startsWith(window.location?.origin || "__none__")) ? buildWorkspaceHeaders(nextInit.headers || (input && input.headers) || {}) : new Headers(nextInit.headers || (input && input.headers) || {});
    const heavy = matchHeavyRoute(url, method);
    let op = activeCraftOp, tempOp = false;
    if (heavy && !op) { op = startCraftProgress(heavy.label, heavy.cost); activeCraftOp = op; tempOp = true; }
    if (op && !nextInit.signal) nextInit.signal = op.controller.signal;
    let response;
    try { response = await nativeFetch(input, nextInit); }
    catch (err) {
      if (err && err.name === "AbortError") { if (op) op.cancelled(); if (tempOp) { activeCraftOp = null; op.disposeSoon(); } throw err; }
      if (op) op.fail(); showErrorPrescription(err, heavy ? heavy.label : "");
      if (tempOp) { activeCraftOp = null; op.disposeSoon(); }
      throw err;
    }
    if (!response.ok && [401, 403, 429].includes(response.status)) showErrorPrescription({ code: String(response.status), message: "" }, heavy ? heavy.label : "");
    if (heavy && response.ok) response.clone().json().then(data => { const st = String(data?.status || ""); if (st.startsWith("BLOCKED")) showErrorPrescription({ code: st, message: data?.blocker || data?.message || "预算/合规闸门已拦截本次请求" }, heavy.label); }).catch(() => {});
    if (tempOp) { activeCraftOp = null; if (response.ok) op.finish(); else op.fail(); op.disposeSoon(); }
    if (method === "POST" && response.ok && url.includes("/api/")) setTimeout(refreshWorkspaceStatus, 60);
    return response;
  };
}
function closeSegMenus() {
  document.querySelectorAll(".seg-more-menu").forEach(m => { m.hidden = true; });
  document.querySelectorAll(".seg-more-trigger").forEach(t => t.setAttribute("aria-expanded", "false"));
  activeSegMenu = null;
}
function enhanceSegment(seg) {
  if (!seg || seg.dataset.craftSeg === "1") return;
  const buttons = [...seg.querySelectorAll(":scope > button.seg-item")];
  if (buttons.length <= 4) return;
  seg.dataset.craftSeg = "1";
  const extra = buttons.slice(4);
  extra.forEach(b => { b.classList.add("seg-overflow-item"); b.style.display = "none"; });
  const trigger = craftEl("button", "seg-item seg-more-trigger", `更多工具 (${extra.length}) ▾`);
  trigger.type = "button"; trigger.setAttribute("aria-haspopup", "menu"); trigger.setAttribute("aria-expanded", "false");
  const menu = craftEl("div", "seg-more-menu"); menu.setAttribute("role", "menu"); menu.hidden = true;
  extra.forEach(b => {
    const item = craftEl("button", "seg-more-item", b.textContent.trim()); item.type = "button"; item.setAttribute("role", "menuitem");
    item.addEventListener("click", () => { closeSegMenus(); b.click(); sync(); }); menu.append(item);
  });
  document.body.appendChild(menu);
  const sync = () => {
    const active = buttons.find(b => b.classList.contains("active")), idx = active ? buttons.indexOf(active) : -1;
    const label = idx >= 4 ? `${active.textContent.trim()} ▾` : `更多工具 (${extra.length}) ▾`;
    if (trigger.textContent !== label) trigger.textContent = label;
    trigger.classList.toggle("active", idx >= 4);
  };
  trigger.addEventListener("click", ev => {
    ev.stopPropagation(); const wasOpen = activeSegMenu === menu && !menu.hidden; closeSegMenus(); if (wasOpen) return;
    const r = trigger.getBoundingClientRect();
    menu.style.left = `${Math.max(8, Math.min(r.left, window.innerWidth - 232))}px`; menu.style.top = `${r.bottom + 6}px`;
    menu.hidden = false; activeSegMenu = menu; trigger.setAttribute("aria-expanded", "true");
  });
  seg.appendChild(trigger);
  new MutationObserver(sync).observe(seg, { subtree: true, attributes: true, attributeFilter: ["class"] });
  sync();
}
function toggleAccountMenu(ev) { if (ev) ev.stopPropagation(); const menu = document.getElementById("account-menu"), btn = document.getElementById("account-menu-btn"); if (!menu) return; const open = menu.hidden; if (open && btn) { const br = btn.getBoundingClientRect(), hb = document.querySelector(".top-nav")?.getBoundingClientRect() || br, width = Math.min(216, window.innerWidth - 24); menu.style.top = `${Math.round(Math.max(br.bottom, hb.bottom) + 8)}px`; menu.style.left = `${Math.round(Math.min(window.innerWidth - width - 12, Math.max(12, br.right - width)))}px`; menu.style.right = "auto"; } menu.hidden = !open; btn?.setAttribute("aria-expanded", String(open)); }
function closeAccountMenu() { const menu = document.getElementById("account-menu"); if (menu && !menu.hidden) { menu.hidden = true; document.getElementById("account-menu-btn")?.setAttribute("aria-expanded", "false"); } }
function enhanceDrawer(container, host) {
  if (!container || container.dataset.craftDrawer === "1") return;
  container.dataset.craftDrawer = "1"; container.classList.add("data-drawer-body"); container.hidden = true;
  const toggle = craftEl("button", "btn-pill outline-blue sm data-drawer-toggle", "数据源与样本 ▾"); toggle.type = "button"; toggle.setAttribute("aria-expanded", "false");
  const setOpen = open => { container.hidden = !open; container.classList.toggle("open", open); toggle.setAttribute("aria-expanded", String(open)); toggle.textContent = open ? "数据源与样本 ▴" : "数据源与样本 ▾"; };
  toggle.addEventListener("click", () => setOpen(container.hidden));
  const hd = host?.querySelector?.(".tile-hd");
  if (hd) hd.appendChild(toggle); else container.parentElement.insertBefore(toggle, container);
  container._craftOpen = () => setOpen(true);
  const panel = container.closest(".tile-card, .omni-panel, .voc-panel, .radar-panel, .drop-tray") || container;
  panel.addEventListener("dragover", e => { if (e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files")) setOpen(true); });
  panel.addEventListener("drop", () => setTimeout(() => setOpen(true), 0), true);
}
const DRAWER_IDS = ["causal-write-controls", "t6-write-controls", "amz-write-controls", "defense-write-controls", "sku-write-controls", "creator-write-controls", "voc-write-controls", "brandguard-write-controls", "brandguard-uncloak-controls", "compaff-write-controls"];
function enhanceUploadDrawers() {
  DRAWER_IDS.forEach(id => { const c = document.getElementById(id); if (c) enhanceDrawer(c, c.closest(".tile-card, .omni-panel, .voc-panel, .radar-panel")); });
  document.querySelectorAll(".drop-tray").forEach(tray => {
    const rows = [...tray.children].filter(ch => ch.tagName === "DIV");
    const action = rows.find(r => r.querySelector?.('input[type="file"], .file-pill, a.btn-pill'));
    if (!action || action.dataset.craftDrawer === "1") return;
    enhanceDrawer(action, tray);
    const header = rows[0]?.querySelector?.(":scope > div") || rows[0], toggle = tray.querySelector(".data-drawer-toggle");
    if (header && toggle) { header.style.flexWrap = "wrap"; header.style.gap = "8px"; toggle.style.marginLeft = "auto"; header.appendChild(toggle); }
  });
}
function sanitizeTextNode(node, aggressive) { const next = humanizeText(node.nodeValue, aggressive); if (next !== node.nodeValue) node.nodeValue = next; }
function sanitizeTree(root, aggressiveRoot = false) {
  if (!root) return;
  const skip = /^(SCRIPT|STYLE|NOSCRIPT|TEXTAREA|INPUT)$/i;
  if (root.nodeType === Node.TEXT_NODE) { const parent = root.parentElement; if (parent && !skip.test(parent.tagName) && !parent.closest(".raw-block")) sanitizeTextNode(root, aggressiveRoot || Boolean(parent.closest(".pill, .decision-tag, .incident-root"))); return; }
  if (root.nodeType !== Node.ELEMENT_NODE && root.nodeType !== Node.DOCUMENT_FRAGMENT_NODE) return;
  if (root.nodeType === Node.ELEMENT_NODE && skip.test(root.tagName)) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walker.nextNode())) {
    const parent = node.parentElement;
    if (!parent || skip.test(parent.tagName) || parent.closest(".raw-block")) continue;
    sanitizeTextNode(node, aggressiveRoot || Boolean(parent.closest(".pill, .decision-tag, .incident-root")));
  }
}
function scheduleSanitize(nodes) {
  if (sanitizeScheduled) return;
  sanitizeScheduled = true;
  Promise.resolve().then(() => { sanitizeScheduled = false; (nodes || [document.body]).forEach(n => sanitizeTree(n)); if (document.body.dataset.workspaceMode === "DEMO_SANDBOX") applyDemoBadges(true); });
}
function installObservers() {
  const observer = new MutationObserver(mutations => {
    const added = [];
    for (const m of mutations) { if (m.type === "childList") m.addedNodes.forEach(n => added.push(n)); else if (m.type === "characterData" && m.target.parentElement) added.push(m.target.parentElement); }
    if (added.length) { enhanceUploadDrawers(); scheduleSanitize(added); }
  });
  observer.observe(document.body, { childList: true, subtree: true, characterData: true });
  document.addEventListener("click", ev => {
    if (!ev.target.closest?.(".seg-more-trigger, .seg-more-menu")) closeSegMenus();
    if (!ev.target.closest?.("#account-menu, #account-menu-btn")) closeAccountMenu();
  });
  document.addEventListener("keydown", ev => { if (ev.key === "Escape") { closeSegMenus(); closeAccountMenu(); } });
  window.addEventListener("unhandledrejection", ev => { if (ev.reason && ev.reason.name === "AbortError") ev.preventDefault(); });
}
function initCraftUI() { const acctMenu = document.getElementById("account-menu"); if (acctMenu && acctMenu.parentElement !== document.body) document.body.appendChild(acctMenu); syncSlotButtons();
  document.querySelectorAll("#sub-01-seg, #sub-02-seg, #sub-03-seg, #sub-04-seg, #sub-05-seg").forEach(enhanceSegment);
  enhanceUploadDrawers();
  Object.entries(WRAP_TARGETS).forEach(([name, [label, cost]]) => wrapHeavyFunction(name, label, cost));
  installObservers(); sanitizeTree(document.body); refreshWorkspaceStatus();
}
if (typeof document !== "undefined") { installFetchWrapper(); if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initCraftUI); else initCraftUI(); }
